// 在 macOS 上把 App 內建的伺服器編成指令列程式來測試：
//   swiftc -O ios/AiFight/GameServer.swift ios/Tests/server/main.swift -o gameserver
//   ./gameserver web 8094 &   然後   node ios/Tests/smoke.mjs 8094
import Foundation

let args = CommandLine.arguments
let root = URL(fileURLWithPath: args.count > 1 ? args[1] : "web", isDirectory: true).standardizedFileURL
let wanted = args.count > 2 ? (UInt16(args[2]) ?? 8080) : 8080

let server = GameServer { path in
    let file = root.appendingPathComponent(path).standardizedFileURL
    guard file.path.hasPrefix(root.path) else { return nil }
    return try? Data(contentsOf: file)
}
server.start(preferred: wanted) { port in
    if let port = port { print("listening on http://localhost:\(port)/  \(GameServer.lanIps())") }
    else { print("failed to start"); exit(1) }
    fflush(stdout)
}
dispatchMain()
