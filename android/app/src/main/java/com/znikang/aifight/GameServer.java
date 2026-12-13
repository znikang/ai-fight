package com.znikang.aifight;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * App 內建的區網伺服器，行為和 server/server.mjs 完全相同：
 *   1. 把遊戲網頁（APK 裡的 assets）提供給這支手機的 WebView 和區網上其他裝置的瀏覽器。
 *   2. GET /info 回傳這支手機的區網位址，讓房主畫面產生 QR code。
 *   3. /ws 是 WebSocket：一位房主（role=host）和最多三位挑戰者（role=guest，編號 1 到 3）；規則見 server/server.mjs，
 *      伺服器只把一方送來的文字訊息原封不動轉給另一方。
 *
 * 只用 JDK 的類別，不依賴 Android，所以可以在電腦上直接用 java 執行來測試（見 main）。
 */
public final class GameServer {
    /** 讀取遊戲檔案；找不到時回傳 null。path 不含開頭的斜線，例如 "vendor/qrcode.js"。 */
    public interface Files { byte[] read(String path) throws IOException; }

    private static final String WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
    private static final int MAX_MESSAGE = 256 * 1024;

    private final Files files;
    private ServerSocket server;
    private volatile int port;
    private final Object lock = new Object();
    private static final int MAX_GUESTS = 3;
    private Peer host;
    private final Peer[] guests = new Peer[MAX_GUESTS + 1];      // guests[1..3]

    public GameServer(Files files) { this.files = files; }

    public int getPort() { return port; }

    /** 先試 preferred 埠，被佔用就讓系統挑一個。回傳實際使用的埠。 */
    public int start(int preferred) throws IOException {
        ServerSocket s;
        try { s = new ServerSocket(preferred); } catch (IOException e) { s = new ServerSocket(0); }
        server = s;
        port = s.getLocalPort();
        final ServerSocket listening = s;
        Thread t = new Thread(() -> {
            while (!listening.isClosed()) {
                try {
                    final Socket c = listening.accept();
                    Thread h = new Thread(() -> handle(c), "aifight-conn");
                    h.setDaemon(true);
                    h.start();
                } catch (IOException e) { break; }
            }
        }, "aifight-accept");
        t.setDaemon(true);
        t.start();
        return port;
    }

    public void stop() {
        try { if (server != null) server.close(); } catch (IOException ignored) { }
        synchronized (lock) {
            if (host != null) host.close();
            for (int n = 1; n <= MAX_GUESTS; n++) { if (guests[n] != null) guests[n].close(); guests[n] = null; }
            host = null;
        }
    }

    // ------------------------------------------------------------------ HTTP

    private void handle(Socket sock) {
        try {
            sock.setTcpNoDelay(true);
            InputStream in = new BufferedInputStream(sock.getInputStream());
            OutputStream out = sock.getOutputStream();
            String request = readLine(in);
            if (request == null) { sock.close(); return; }
            Map<String, String> headers = new HashMap<>();
            for (String line; (line = readLine(in)) != null && !line.isEmpty(); ) {
                int i = line.indexOf(':');
                if (i > 0) headers.put(line.substring(0, i).trim().toLowerCase(Locale.ROOT), line.substring(i + 1).trim());
            }
            String[] parts = request.split(" ");
            if (parts.length < 2 || !parts[0].equals("GET")) { respond(out, 405, "text/plain", "method not allowed".getBytes(StandardCharsets.UTF_8)); sock.close(); return; }
            String target = parts[1], query = "";
            int q = target.indexOf('?');
            if (q >= 0) { query = target.substring(q + 1); target = target.substring(0, q); }
            String path = URLDecoder.decode(target, "UTF-8");

            if (path.equals("/ws") && headers.containsKey("sec-websocket-key")) {
                webSocket(sock, in, out, headers.get("sec-websocket-key"), query.contains("role=host"));
                return;
            }
            if (path.equals("/info")) {
                StringBuilder sb = new StringBuilder("{\"fight\":1,\"ips\":[");
                List<String> ips = lanIps();
                for (int i = 0; i < ips.size(); i++) sb.append(i > 0 ? "," : "").append('"').append(ips.get(i)).append('"');
                boolean h; int g = 0;
                synchronized (lock) { h = host != null; for (int n = 1; n <= MAX_GUESTS; n++) if (guests[n] != null) g++; }
                sb.append("],\"port\":").append(port).append(",\"host\":").append(h).append(",\"guest\":").append(g > 0).append(",\"guests\":").append(g).append('}');
                respond(out, 200, "application/json", sb.toString().getBytes(StandardCharsets.UTF_8));
                sock.close();
                return;
            }
            if (path.endsWith("/")) path += "index.html";
            String rel = path.startsWith("/") ? path.substring(1) : path;
            byte[] data = rel.contains("..") || rel.contains("\\") ? null : files.read(rel);
            if (data == null) respond(out, 404, "text/plain", "not found".getBytes(StandardCharsets.UTF_8));
            else respond(out, 200, mime(rel), data);
            sock.close();
        } catch (Exception e) {
            try { sock.close(); } catch (IOException ignored) { }
        }
    }

    private static void respond(OutputStream out, int code, String type, byte[] body) throws IOException {
        String status = code == 200 ? "OK" : code == 404 ? "Not Found" : "Error";
        String head = "HTTP/1.1 " + code + " " + status + "\r\nContent-Type: " + type + "\r\nContent-Length: " + body.length
                + "\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n";
        out.write(head.getBytes(StandardCharsets.UTF_8));
        out.write(body);
        out.flush();
    }

    private static String mime(String path) {
        String p = path.toLowerCase(Locale.ROOT);
        if (p.endsWith(".html")) return "text/html; charset=utf-8";
        if (p.endsWith(".js") || p.endsWith(".mjs")) return "application/javascript; charset=utf-8";
        if (p.endsWith(".css")) return "text/css; charset=utf-8";
        if (p.endsWith(".json")) return "application/json";
        if (p.endsWith(".png")) return "image/png";
        if (p.endsWith(".jpg") || p.endsWith(".jpeg")) return "image/jpeg";
        if (p.endsWith(".svg")) return "image/svg+xml";
        if (p.endsWith(".glb")) return "model/gltf-binary";
        return "application/octet-stream";
    }

    /** 讀一行（到 \n 為止，去掉 \r）。逐位元組讀，才不會吃掉後面 WebSocket 的資料。 */
    private static String readLine(InputStream in) throws IOException {
        ByteArrayOutputStream buf = new ByteArrayOutputStream(128);
        for (int n = 0; n < 16384; n++) {
            int c = in.read();
            if (c < 0) return buf.size() == 0 ? null : buf.toString("UTF-8");
            if (c == '\n') return buf.toString("UTF-8");
            if (c != '\r') buf.write(c);
        }
        throw new IOException("header line too long");
    }

    /** 這台裝置在區網上的 IPv4 位址（Wi-Fi、熱點都算），行動網路與 VPN 介面略過。 */
    public static List<String> lanIps() {
        List<String> wifi = new ArrayList<>(), other = new ArrayList<>();
        String[] skip = { "rmnet", "ccmni", "v4-", "tun", "dummy", "ppp", "pdp", "clat", "ims" };
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!ni.isUp() || ni.isLoopback()) continue;
                String name = ni.getName();
                boolean skipped = false;
                for (String s : skip) if (name.startsWith(s)) skipped = true;
                if (skipped) continue;
                for (InetAddress a : Collections.list(ni.getInetAddresses())) {
                    if (a instanceof Inet4Address && a.isSiteLocalAddress()) (name.startsWith("wlan") ? wifi : other).add(a.getHostAddress());
                }
            }
        } catch (Exception ignored) { }
        wifi.addAll(other);
        return wifi;
    }

    // ------------------------------------------------------------- WebSocket

    private static final class Peer {
        final Socket sock; final OutputStream out;
        Peer(Socket sock, OutputStream out) { this.sock = sock; this.out = out; }
        synchronized void send(String text) {
            try { out.write(frame(text.getBytes(StandardCharsets.UTF_8), 1)); out.flush(); } catch (IOException e) { close(); }
        }
        void close() { try { sock.close(); } catch (IOException ignored) { } }
    }

    private static byte[] frame(byte[] body, int opcode) {
        ByteArrayOutputStream o = new ByteArrayOutputStream(body.length + 10);
        o.write(0x80 | opcode);
        if (body.length < 126) o.write(body.length);
        else if (body.length < 65536) { o.write(126); o.write(body.length >> 8); o.write(body.length & 0xff); }
        else { o.write(127); for (int i = 7; i >= 0; i--) o.write((int) (((long) body.length >> (8 * i)) & 0xff)); }
        o.write(body, 0, body.length);
        return o.toByteArray();
    }

    private void webSocket(Socket sock, InputStream in, OutputStream out, String key, boolean isHost) throws Exception {
        byte[] sha = MessageDigest.getInstance("SHA-1").digest((key + WS_GUID).getBytes(StandardCharsets.US_ASCII));
        String accept = Base64.getEncoder().encodeToString(sha);
        out.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: "
                + accept + "\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
        out.flush();

        Peer me = new Peer(sock, out);
        int id = 0;
        synchronized (lock) {
            if (isHost) {
                if (host != null) host.close();                // 房主重新整理：新的連線取代舊的
                host = me;
                for (int n = 1; n <= MAX_GUESTS; n++) if (guests[n] != null) {
                    me.send("{\"t\":\"_peer\",\"on\":true,\"id\":" + n + "}"); guests[n].send("{\"t\":\"_peer\",\"on\":true}");
                }
            } else {
                if (host == null) { me.send("{\"t\":\"_nohost\"}"); me.close(); return; }
                for (int n = 1; n <= MAX_GUESTS && id == 0; n++) if (guests[n] == null) id = n;
                if (id == 0) { me.send("{\"t\":\"_full\"}"); me.close(); return; }
                guests[id] = me;
                me.send("{\"t\":\"_you\",\"id\":" + id + "}"); me.send("{\"t\":\"_peer\",\"on\":true}");
                host.send("{\"t\":\"_peer\",\"on\":true,\"id\":" + id + "}");
            }
        }

        try {
            ByteArrayOutputStream message = new ByteArrayOutputStream();
            for (;;) {
                int b0 = in.read(), b1 = in.read();
                if (b0 < 0 || b1 < 0) break;
                boolean fin = (b0 & 0x80) != 0, masked = (b1 & 0x80) != 0;
                int opcode = b0 & 0x0f;
                long len = b1 & 0x7f;
                if (len == 126) len = ((long) readByte(in) << 8) | readByte(in);
                else if (len == 127) { len = 0; for (int i = 0; i < 8; i++) len = (len << 8) | readByte(in); }
                if (len < 0 || len > MAX_MESSAGE) break;
                byte[] mask = new byte[4];
                if (masked) readFully(in, mask);
                byte[] data = new byte[(int) len];
                readFully(in, data);
                if (masked) for (int i = 0; i < data.length; i++) data[i] ^= mask[i & 3];
                if (opcode == 8) break;
                if (opcode == 9) { synchronized (me) { out.write(frame(data, 10)); out.flush(); } continue; }
                if (opcode == 1 || opcode == 0) {
                    message.write(data, 0, data.length);
                    if (message.size() > MAX_MESSAGE) break;
                    if (fin) {
                        String text = message.toString("UTF-8");
                        message.reset();
                        if (text.startsWith("{")) {
                            List<Peer> to = new ArrayList<>();
                            synchronized (lock) {
                                if (isHost) { for (int n = 1; n <= MAX_GUESTS; n++) if (guests[n] != null) to.add(guests[n]); }
                                else if (host != null) to.add(host);
                            }
                            String out2 = isHost ? text : id + text;      // 挑戰者的訊息前面加上他的編號
                            for (Peer p : to) p.send(out2);
                        }
                    }
                }
            }
        } catch (IOException ignored) {
        } finally {
            List<Peer> drop = new ArrayList<>();
            Peer tellHost = null;
            synchronized (lock) {
                if (isHost && host == me) {
                    host = null;
                    for (int n = 1; n <= MAX_GUESTS; n++) if (guests[n] != null) { drop.add(guests[n]); guests[n] = null; }
                } else if (!isHost && id > 0 && guests[id] == me) { guests[id] = null; tellHost = host; }
            }
            if (tellHost != null) tellHost.send("{\"t\":\"_peer\",\"on\":false,\"id\":" + id + "}");
            for (Peer p : drop) { p.send("{\"t\":\"_peer\",\"on\":false}"); p.close(); }   // 房主離開，房間關閉
            me.close();
        }
    }

    private static int readByte(InputStream in) throws IOException {
        int c = in.read();
        if (c < 0) throw new IOException("closed");
        return c;
    }

    private static void readFully(InputStream in, byte[] buf) throws IOException {
        int off = 0;
        while (off < buf.length) {
            int n = in.read(buf, off, buf.length - off);
            if (n < 0) throw new IOException("closed");
            off += n;
        }
    }

    /** 在電腦上測試用：java GameServer.java ../../../../../../../web 8093 */
    public static void main(String[] args) throws Exception {
        final java.io.File root = new java.io.File(args.length > 0 ? args[0] : "web").getCanonicalFile();
        GameServer s = new GameServer(path -> {
            java.io.File f = new java.io.File(root, path).getCanonicalFile();
            if (!f.getPath().startsWith(root.getPath()) || !f.isFile()) return null;
            return java.nio.file.Files.readAllBytes(f.toPath());
        });
        int port = s.start(args.length > 1 ? Integer.parseInt(args[1]) : 8080);
        System.out.println("listening on http://localhost:" + port + "/  " + lanIps());
        Thread.currentThread().join();
    }
}
