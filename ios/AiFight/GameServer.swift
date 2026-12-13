import Foundation
import Network
import CryptoKit

/// App 內建的區網伺服器，行為和 server/server.mjs、Android 的 GameServer.java 完全相同：
///   1. 把遊戲網頁（App 裡的 web 資料夾）提供給這支手機的 WebView 和區網上其他裝置的瀏覽器。
///   2. GET /info 回傳這支手機的區網位址，讓房主畫面產生 QR code。
///   3. /ws 是 WebSocket：一位房主（role=host）和最多三位挑戰者（role=guest，編號 1 到 3）；規則見 server/server.mjs，
///      伺服器只把一方送來的文字訊息原封不動轉給另一方。
///
/// 只用 Foundation、Network、CryptoKit，所以也能在 macOS 上編成指令列程式測試（見 ios/Tests/server）。
/// 所有連線都在同一條序列佇列上處理，不需要鎖。
final class GameServer {
    /// 讀取遊戲檔案；找不到時回傳 nil。path 不含開頭的斜線，例如 "vendor/qrcode.js"。
    typealias FileReader = (String) -> Data?

    private static let wsGuid = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
    fileprivate static let maxMessage = 256 * 1024

    private let readFile: FileReader
    private let queue = DispatchQueue(label: "com.znikang.aifight.server")
    private var listener: NWListener?
    private(set) var port: UInt16 = 0
    fileprivate var host: Connection?
    fileprivate static let maxGuests = 3
    fileprivate var guests: [Connection?] = [nil, nil, nil, nil]      // guests[1...3]

    init(readFile: @escaping FileReader) { self.readFile = readFile }

    /// 先試 preferred 埠，被佔用就讓系統挑一個。完成後在主執行緒回呼實際的埠；失敗回傳 nil。
    func start(preferred: UInt16 = 8080, completion: @escaping (UInt16?) -> Void) {
        queue.async { self.listen(on: preferred, completion: completion) }
    }

    private func listen(on wanted: UInt16, completion: @escaping (UInt16?) -> Void) {
        let params = NWParameters.tcp
        params.allowLocalEndpointReuse = true
        if let tcp = params.defaultProtocolStack.transportProtocol as? NWProtocolTCP.Options { tcp.noDelay = true }
        let nwPort: NWEndpoint.Port = wanted == 0 ? .any : (NWEndpoint.Port(rawValue: wanted) ?? .any)
        guard let l = try? NWListener(using: params, on: nwPort) else {
            if wanted != 0 { listen(on: 0, completion: completion) } else { DispatchQueue.main.async { completion(nil) } }
            return
        }
        var reported = false
        l.stateUpdateHandler = { [weak self] state in
            guard let self = self else { return }
            switch state {
            case .ready:
                self.port = l.port?.rawValue ?? 0
                if !reported { reported = true; let p = self.port; DispatchQueue.main.async { completion(p) } }
            case .failed:
                l.cancel()
                if self.listener === l { self.listener = nil }
                if !reported {
                    reported = true
                    if wanted != 0 { self.listen(on: 0, completion: completion) } else { DispatchQueue.main.async { completion(nil) } }
                }
            default: break
            }
        }
        l.newConnectionHandler = { [weak self] conn in
            guard let self = self else { conn.cancel(); return }
            Connection(conn, server: self).start(on: self.queue)
        }
        listener = l
        l.start(queue: queue)
    }

    var isRunning: Bool { queue.sync { listener != nil } }

    func stop() {
        queue.async {
            self.listener?.cancel(); self.listener = nil
            self.host?.close()
            for n in 1...GameServer.maxGuests { self.guests[n]?.close(); self.guests[n] = nil }
            self.host = nil
        }
    }

    // MARK: HTTP

    fileprivate func respond(to c: Connection, path rawPath: String, query: String) {
        var path = rawPath.removingPercentEncoding ?? rawPath
        if path == "/info" {
            let info: [String: Any] = ["fight": 1, "ips": GameServer.lanIps(), "port": Int(port), "host": host != nil, "guest": guests.contains { $0 != nil }, "guests": guests.filter { $0 != nil }.count]
            let body = (try? JSONSerialization.data(withJSONObject: info)) ?? Data("{}".utf8)
            c.sendHTTP(200, type: "application/json", body: body)
            return
        }
        if path.hasSuffix("/") { path += "index.html" }
        let rel = path.hasPrefix("/") ? String(path.dropFirst()) : path
        if rel.contains("..") || rel.contains("\\") || rel.isEmpty {
            c.sendHTTP(404, type: "text/plain", body: Data("not found".utf8)); return
        }
        if let data = readFile(rel) { c.sendHTTP(200, type: GameServer.mime(rel), body: data) }
        else { c.sendHTTP(404, type: "text/plain", body: Data("not found".utf8)) }
    }

    private static func mime(_ path: String) -> String {
        let p = path.lowercased()
        if p.hasSuffix(".html") { return "text/html; charset=utf-8" }
        if p.hasSuffix(".js") || p.hasSuffix(".mjs") { return "application/javascript; charset=utf-8" }
        if p.hasSuffix(".css") { return "text/css; charset=utf-8" }
        if p.hasSuffix(".json") { return "application/json" }
        if p.hasSuffix(".png") { return "image/png" }
        if p.hasSuffix(".jpg") || p.hasSuffix(".jpeg") { return "image/jpeg" }
        if p.hasSuffix(".svg") { return "image/svg+xml" }
        if p.hasSuffix(".glb") { return "model/gltf-binary" }
        return "application/octet-stream"
    }

    /// 這台裝置在區網上的 IPv4 位址。en 是 Wi-Fi，bridge / ap 是個人熱點；行動網路與 VPN 介面略過。
    static func lanIps() -> [String] {
        var found: [(name: String, ip: String)] = []
        var list: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&list) == 0, let first = list else { return [] }
        defer { freeifaddrs(list) }
        var cursor: UnsafeMutablePointer<ifaddrs>? = first
        while let p = cursor {
            let entry = p.pointee
            cursor = entry.ifa_next
            guard let sa = entry.ifa_addr, sa.pointee.sa_family == sa_family_t(AF_INET) else { continue }
            let flags = Int32(entry.ifa_flags)
            guard (flags & IFF_UP) != 0, (flags & IFF_LOOPBACK) == 0 else { continue }
            let name = String(cString: entry.ifa_name)
            guard name.hasPrefix("en") || name.hasPrefix("bridge") || name.hasPrefix("ap") else { continue }
            var buf = [CChar](repeating: 0, count: Int(NI_MAXHOST))
            if getnameinfo(sa, socklen_t(sa.pointee.sa_len), &buf, socklen_t(buf.count), nil, 0, NI_NUMERICHOST) == 0 {
                let ip = String(cString: buf)
                if !ip.hasPrefix("169.254.") { found.append((name, ip)) }
            }
        }
        return found.sorted { ($0.name == "en0" ? 0 : 1) < ($1.name == "en0" ? 0 : 1) }.map { $0.ip }
    }

    // MARK: WebSocket

    fileprivate func upgrade(_ c: Connection, key: String, isHost: Bool) {
        let digest = Insecure.SHA1.hash(data: Data((key + GameServer.wsGuid).utf8))
        let accept = Data(digest).base64EncodedString()
        c.sendRaw(Data("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: \(accept)\r\n\r\n".utf8))
        c.isHost = isHost
        if isHost {                        // 房主重新整理：新的連線取代舊的
            c.isSocket = true
            let old = host
            host = c
            old?.close()
            for n in 1...GameServer.maxGuests {
                if let g = guests[n] { c.sendText("{\"t\":\"_peer\",\"on\":true,\"id\":\(n)}"); g.sendText("{\"t\":\"_peer\",\"on\":true}") }
            }
            return
        }
        guard let h = host else { c.sendText("{\"t\":\"_nohost\"}"); c.closeAfterSend(); return }
        guard let id = (1...GameServer.maxGuests).first(where: { guests[$0] == nil }) else { c.sendText("{\"t\":\"_full\"}"); c.closeAfterSend(); return }
        c.isSocket = true
        c.guestId = id
        guests[id] = c
        c.sendText("{\"t\":\"_you\",\"id\":\(id)}")
        c.sendText("{\"t\":\"_peer\",\"on\":true}")
        h.sendText("{\"t\":\"_peer\",\"on\":true,\"id\":\(id)}")
    }

    /// 房主的訊息轉給每一位挑戰者；挑戰者的訊息前面加上他的編號再轉給房主
    fileprivate func relay(from c: Connection, text: String) {
        guard text.hasPrefix("{") else { return }
        if c.isHost { for n in 1...GameServer.maxGuests { guests[n]?.sendText(text) } }
        else if c.guestId > 0 { host?.sendText("\(c.guestId)" + text) }
    }

    fileprivate func closed(_ c: Connection) {
        guard c.isSocket else { return }
        if c.isHost {
            guard host === c else { return }
            host = nil
            for n in 1...GameServer.maxGuests {
                if let g = guests[n] { g.sendText("{\"t\":\"_peer\",\"on\":false}"); g.closeAfterSend() }   // 房主離開，房間關閉
                guests[n] = nil
            }
        } else {
            let id = c.guestId
            guard id > 0, guests[id] === c else { return }
            guests[id] = nil
            host?.sendText("{\"t\":\"_peer\",\"on\":false,\"id\":\(id)}")
        }
    }
}

/// 一條 TCP 連線：先當 HTTP 處理，收到 /ws 的升級要求後改當 WebSocket。
fileprivate final class Connection {
    private let conn: NWConnection
    private unowned let server: GameServer
    private var buffer = [UInt8]()
    private var message = [UInt8]()
    private var finished = false
    var isSocket = false
    var isHost = false
    var guestId = 0
    private var upgraded = false

    init(_ conn: NWConnection, server: GameServer) { self.conn = conn; self.server = server }

    func start(on queue: DispatchQueue) {
        conn.stateUpdateHandler = { [self] state in
            switch state {
            case .failed, .cancelled: self.finish()
            default: break
            }
        }
        conn.start(queue: queue)
        receive()
    }

    private func receive() {
        conn.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [self] data, _, isComplete, error in
            if let data = data, !data.isEmpty {
                self.buffer.append(contentsOf: data)
                if self.upgraded { self.parseFrames() } else { self.parseRequest() }
            }
            if isComplete || error != nil { self.close(); return }
            if !self.finished { self.receive() }
        }
    }

    // MARK: HTTP request

    private func parseRequest() {
        guard let end = headerEnd() else {
            if buffer.count > 32768 { close() }
            return
        }
        let head = String(decoding: buffer[0..<end], as: UTF8.self)
        buffer.removeFirst(end + 4)
        let lines = head.components(separatedBy: "\r\n")
        let parts = (lines.first ?? "").split(separator: " ")
        guard parts.count >= 2, parts[0] == "GET" else {
            sendHTTP(405, type: "text/plain", body: Data("method not allowed".utf8)); return
        }
        var headers = [String: String]()
        for line in lines.dropFirst() {
            guard let i = line.firstIndex(of: ":") else { continue }
            headers[line[..<i].trimmingCharacters(in: .whitespaces).lowercased()] = line[line.index(after: i)...].trimmingCharacters(in: .whitespaces)
        }
        let target = String(parts[1])
        var path = target, query = ""
        if let q = target.firstIndex(of: "?") { path = String(target[..<q]); query = String(target[target.index(after: q)...]) }
        if path == "/ws", let key = headers["sec-websocket-key"] {
            upgraded = true
            server.upgrade(self, key: key, isHost: query.contains("role=host"))
            if !buffer.isEmpty { parseFrames() }
        } else {
            server.respond(to: self, path: path, query: query)
        }
    }

    private func headerEnd() -> Int? {
        guard buffer.count >= 4 else { return nil }
        for i in 0...(buffer.count - 4) where buffer[i] == 13 && buffer[i + 1] == 10 && buffer[i + 2] == 13 && buffer[i + 3] == 10 { return i }
        return nil
    }

    func sendHTTP(_ code: Int, type: String, body: Data) {
        let status = code == 200 ? "OK" : code == 404 ? "Not Found" : "Error"
        var out = Data("HTTP/1.1 \(code) \(status)\r\nContent-Type: \(type)\r\nContent-Length: \(body.count)\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n".utf8)
        out.append(body)
        conn.send(content: out, completion: .contentProcessed { [self] _ in self.close() })
    }

    // MARK: WebSocket frames

    private func parseFrames() {
        while !finished {
            guard buffer.count >= 2 else { return }
            let fin = (buffer[0] & 0x80) != 0, opcode = buffer[0] & 0x0f, masked = (buffer[1] & 0x80) != 0
            var len = Int(buffer[1] & 0x7f), offset = 2
            if len == 126 {
                guard buffer.count >= 4 else { return }
                len = Int(buffer[2]) << 8 | Int(buffer[3]); offset = 4
            } else if len == 127 {
                guard buffer.count >= 10 else { return }
                var big: UInt64 = 0
                for i in 2..<10 { big = big << 8 | UInt64(buffer[i]) }
                guard big <= UInt64(GameServer.maxMessage) else { close(); return }
                len = Int(big); offset = 10
            }
            guard len <= GameServer.maxMessage else { close(); return }
            let dataStart = offset + (masked ? 4 : 0), need = dataStart + len
            guard buffer.count >= need else { return }
            var data = Array(buffer[dataStart..<need])
            if masked { for i in 0..<data.count { data[i] ^= buffer[offset + (i & 3)] } }
            buffer.removeFirst(need)
            switch opcode {
            case 8: close(); return
            case 9: sendFrame(data, opcode: 10)
            case 0, 1:
                message.append(contentsOf: data)
                if message.count > GameServer.maxMessage { close(); return }
                if fin {
                    let text = String(decoding: message, as: UTF8.self)
                    message.removeAll(keepingCapacity: true)
                    server.relay(from: self, text: text)
                }
            default: break
            }
        }
    }

    private func sendFrame(_ body: [UInt8], opcode: UInt8) {
        guard !finished else { return }
        var out = [UInt8]()
        out.reserveCapacity(body.count + 10)
        out.append(0x80 | opcode)
        if body.count < 126 { out.append(UInt8(body.count)) }
        else if body.count < 65536 { out.append(126); out.append(UInt8(body.count >> 8)); out.append(UInt8(body.count & 0xff)) }
        else {
            out.append(127)
            let n = UInt64(body.count)
            for i in stride(from: 56, through: 0, by: -8) { out.append(UInt8((n >> UInt64(i)) & 0xff)) }
        }
        out.append(contentsOf: body)
        conn.send(content: Data(out), completion: .contentProcessed { _ in })
    }

    func sendText(_ text: String) { sendFrame(Array(text.utf8), opcode: 1) }
    func sendRaw(_ data: Data) { conn.send(content: data, completion: .contentProcessed { _ in }) }

    /// 把已排入的資料送完再關閉。
    func closeAfterSend() {
        conn.send(content: nil, contentContext: .finalMessage, isComplete: true, completion: .contentProcessed { [self] _ in self.close() })
    }

    func close() {
        guard !finished else { return }
        conn.cancel()
        finish()
    }

    private func finish() {
        guard !finished else { return }
        finished = true
        server.closed(self)
    }
}
