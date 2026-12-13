#!/usr/bin/env node
// 區網對戰伺服器（開發用，也是 App 內建伺服器的參考實作）。不需要安裝任何套件。
//
//   node server/server.mjs            預設 8080 埠
//   PORT=9000 node server/server.mjs
//
// 做三件事，Android / iOS App 內建的伺服器也是同樣的行為：
//   1. 把 web/ 資料夾當成網站提供給同一個 Wi-Fi 上的瀏覽器。
//   2. GET /info 回傳這台機器的區網位址，讓房主畫面產生 QR code。
//   3. /ws 是 WebSocket：一位房主（role=host）和最多三位挑戰者（role=guest，編號 1 到 3）。
//      伺服器只負責轉送文字訊息，不看內容：
//        房主送的訊息   → 原封不動轉給每一位挑戰者
//        挑戰者送的訊息 → 前面加上一個數字（他的編號）再轉給房主，例如 2{"t":"in",...}
//      伺服器自己發的控制訊息都以底線開頭：
//        {"t":"_you","id":n}                    給剛連上的挑戰者：你的編號
//        {"t":"_peer","on":true|false}          給挑戰者：房主上線 / 離線
//        {"t":"_peer","on":true|false,"id":n}   給房主：n 號挑戰者上線 / 離線
//        {"t":"_full"}                          房間滿了
//        {"t":"_nohost"}                        還沒有人開房
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const PORT = Number(process.env.PORT) || 8080;
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml', '.glb': 'model/gltf-binary', '.ico': 'image/x-icon' };
const MAX_MESSAGE = 256 * 1024;

function lanIps() {
  const out = [];
  for (const list of Object.values(os.networkInterfaces())) {
    for (const a of list || []) if (a.family === 'IPv4' && !a.internal) out.push(a.address);
  }
  return out;
}

const MAX_GUESTS = 3;
const peers = { host: null, guests: [null, null, null, null] };       // guests[1..3]
const guestList = () => peers.guests.filter(Boolean);

const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://localhost');
  if (url.pathname === '/info') {
    res.writeHead(200, { 'content-type': 'application/json', 'cache-control': 'no-store' });
    res.end(JSON.stringify({ fight: 1, ips: lanIps(), port: PORT, host: !!peers.host, guest: guestList().length > 0, guests: guestList().length }));
    return;
  }
  let rel = decodeURIComponent(url.pathname);
  if (rel.endsWith('/')) rel += 'index.html';
  const file = path.resolve(ROOT, '.' + rel);
  if (file !== ROOT && !file.startsWith(ROOT + path.sep)) { res.writeHead(403); res.end(); return; }
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404, { 'content-type': 'text/plain' }); res.end('not found'); return; }
    res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream', 'cache-control': 'no-cache' });
    res.end(data);
  });
});

// ---- WebSocket（RFC 6455，只處理文字訊息）----
function frame(text, opcode = 1) {
  const body = Buffer.from(text);
  let head;
  if (body.length < 126) head = Buffer.from([0x80 | opcode, body.length]);
  else if (body.length < 65536) { head = Buffer.alloc(4); head[0] = 0x80 | opcode; head[1] = 126; head.writeUInt16BE(body.length, 2); }
  else { head = Buffer.alloc(10); head[0] = 0x80 | opcode; head[1] = 127; head.writeBigUInt64BE(BigInt(body.length), 2); }
  return Buffer.concat([head, body]);
}
const sendTo = (sock, obj) => { if (sock && !sock.destroyed) sock.write(frame(typeof obj === 'string' ? obj : JSON.stringify(obj))); };

server.on('upgrade', (req, sock) => {
  const url = new URL(req.url, 'http://localhost');
  const key = req.headers['sec-websocket-key'];
  if (url.pathname !== '/ws' || !key) { sock.destroy(); return; }
  const accept = crypto.createHash('sha1').update(key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
  sock.write('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ' + accept + '\r\n\r\n');
  sock.setNoDelay(true);

  const role = url.searchParams.get('role') === 'host' ? 'host' : 'guest';
  let id = 0;
  if (role === 'guest') {
    if (!peers.host) { sendTo(sock, { t: '_nohost' }); sock.end(frame('', 8)); return; }
    for (let n = 1; n <= MAX_GUESTS && !id; n++) if (!peers.guests[n]) id = n;
    if (!id) { sendTo(sock, { t: '_full' }); sock.end(frame('', 8)); return; }
    peers.guests[id] = sock;
    sendTo(sock, { t: '_you', id }); sendTo(sock, { t: '_peer', on: true });
    sendTo(peers.host, { t: '_peer', on: true, id });
  } else {
    if (peers.host) peers.host.destroy();                              // 房主重新整理：新的連線取代舊的
    peers.host = sock;
    for (let n = 1; n <= MAX_GUESTS; n++) if (peers.guests[n]) { sendTo(sock, { t: '_peer', on: true, id: n }); sendTo(peers.guests[n], { t: '_peer', on: true }); }
  }
  console.log(`[${new Date().toLocaleTimeString()}] ${role === 'host' ? '房主' : id + ' 號挑戰者'}連線 ${sock.remoteAddress}`);

  let buf = Buffer.alloc(0), parts = [];
  sock.on('data', chunk => {
    buf = Buffer.concat([buf, chunk]);
    for (;;) {
      if (buf.length < 2) return;
      const fin = buf[0] & 0x80, opcode = buf[0] & 0x0f, masked = buf[1] & 0x80;
      let len = buf[1] & 0x7f, off = 2;
      if (len === 126) { if (buf.length < 4) return; len = buf.readUInt16BE(2); off = 4; }
      else if (len === 127) { if (buf.length < 10) return; len = Number(buf.readBigUInt64BE(2)); off = 10; }
      if (len > MAX_MESSAGE) { sock.destroy(); return; }
      const need = off + (masked ? 4 : 0) + len;
      if (buf.length < need) return;
      let data = buf.subarray(off + (masked ? 4 : 0), need);
      if (masked) { const m = buf.subarray(off, off + 4); data = Buffer.from(data); for (let i = 0; i < data.length; i++) data[i] ^= m[i & 3]; }
      buf = buf.subarray(need);
      if (opcode === 8) { sock.end(frame('', 8)); return; }
      if (opcode === 9) { sock.write(Buffer.concat([Buffer.from([0x8a, data.length]), data.subarray(0, 125)])); continue; }
      if (opcode === 1 || opcode === 0) {
        parts.push(data);
        if (fin) { const msg = Buffer.concat(parts).toString(); parts = []; if (msg[0] === '{') { if (role === 'host') for (const g of guestList()) sendTo(g, msg); else sendTo(peers.host, id + msg); } }
      }
    }
  });
  const gone = () => {
    if (role === 'host') {
      if (peers.host !== sock) return;
      peers.host = null;
      for (let n = 1; n <= MAX_GUESTS; n++) { const g = peers.guests[n]; if (g) { sendTo(g, { t: '_peer', on: false }); g.end(frame('', 8)); peers.guests[n] = null; } }   // 房主離開，房間關閉
    } else {
      if (peers.guests[id] !== sock) return;
      peers.guests[id] = null;
      sendTo(peers.host, { t: '_peer', on: false, id });
    }
    console.log(`[${new Date().toLocaleTimeString()}] ${role === 'host' ? '房主' : id + ' 號挑戰者'}離線`);
  };
  sock.on('close', gone); sock.on('error', gone);
});

server.listen(PORT, '0.0.0.0', () => {
  console.log('i肉搏戰 區網伺服器已啟動');
  console.log(`  這台電腦：  http://localhost:${PORT}/`);
  for (const ip of lanIps()) console.log(`  同一個 Wi-Fi：http://${ip}:${PORT}/`);
  console.log('在其中一台裝置按「開房對戰」，其他裝置（最多三台）掃畫面上的 QR code 加入。Ctrl+C 結束。');
});
