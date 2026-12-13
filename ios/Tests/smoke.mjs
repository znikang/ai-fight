// 區網伺服器的行為測試：Node 版、Android 的 Java 版、iOS 的 Swift 版都要通過。需要 Node 22 以上。
//   node ios/Tests/smoke.mjs 8080
const port = process.argv[2] || 8080, base = `http://127.0.0.1:${port}`;
const fail = msg => { console.error('FAIL: ' + msg); process.exit(1); };
const ok = msg => console.log('ok   ' + msg);
setTimeout(() => fail('timed out'), 20000).unref();

const info = await (await fetch(base + '/info')).json();
if (info.fight !== 1 || info.port !== Number(port) || !Array.isArray(info.ips)) fail('/info ' + JSON.stringify(info));
ok('/info ' + JSON.stringify(info));
const index = await fetch(base + '/');
if (index.status !== 200 || !(await index.text()).includes('<title>')) fail('GET /');
if (!/text\/html/.test(index.headers.get('content-type'))) fail('content-type of /');
ok('GET / serves index.html');
const js = await fetch(base + '/vendor/qrcode.js');
if (js.status !== 200 || !/javascript/.test(js.headers.get('content-type'))) fail('GET /vendor/qrcode.js');
const models = await fetch(base + '/models.js');
if (models.status !== 200 || (await models.arrayBuffer()).byteLength < 1e6) fail('GET /models.js (large file)');
ok('static files, including the 2 MB model file');
if ((await fetch(base + '/nope.txt')).status !== 404) fail('missing file should be 404');
if ((await fetch(base + '/%2e%2e/%2e%2e/etc/passwd')).status === 200) fail('path traversal');
ok('404 and path traversal');

function open(role) {
  const ws = new WebSocket(`ws://127.0.0.1:${port}/ws?role=${role}`), queue = [], waiters = [];
  ws.onmessage = e => { const w = waiters.shift(); if (w) w(e.data); else queue.push(e.data); };
  ws.next = () => new Promise(res => { if (queue.length) res(queue.shift()); else waiters.push(res); });
  ws.closed = new Promise(res => { ws.onclose = () => res(); });
  ws.ready = new Promise((res, rej) => { ws.onopen = () => res(ws); ws.onerror = () => rej(new Error('ws error ' + role)); });
  return ws;
}
const expect = async (ws, want, what) => { const got = await ws.next(); if (got !== want) fail(`${what}: got ${String(got).slice(0, 120)}`); };

const early = open('guest'); await early.ready;
await expect(early, '{"t":"_nohost"}', 'guest before host'); await early.closed;
ok('guest before host is told _nohost and disconnected');

const host = open('host'); await host.ready;
const guest = open('guest'); await guest.ready;
await expect(guest, '{"t":"_you","id":1}', 'guest is told its number');
await expect(guest, '{"t":"_peer","on":true}', 'guest sees host');
await expect(host, '{"t":"_peer","on":true,"id":1}', 'host sees guest 1');
ok('host and guest are paired');

const small = JSON.stringify({ t: 'in', mx: 0.5, mz: -1, block: true, text: '格擋 ✓' });
guest.send(small); await expect(host, '1' + small, 'guest → host, tagged with its number');
const medium = JSON.stringify({ t: 's', pad: 'x'.repeat(3000) });
host.send(medium); await expect(guest, medium, 'host → guest (16-bit length)');
const large = JSON.stringify({ t: 's', pad: '招'.repeat(30000) });
host.send(large); await expect(guest, large, 'host → guest (64-bit length)');
for (let i = 0; i < 200; i++) host.send(JSON.stringify({ t: 's', i }));
for (let i = 0; i < 200; i++) await expect(guest, JSON.stringify({ t: 's', i }), 'ordering');
ok('messages relay both ways, any size, in order');

const g2 = open('guest'); await g2.ready;
await expect(g2, '{"t":"_you","id":2}', 'second guest number'); await expect(g2, '{"t":"_peer","on":true}', 'second guest sees host');
await expect(host, '{"t":"_peer","on":true,"id":2}', 'host sees guest 2');
const g3 = open('guest'); await g3.ready;
await expect(g3, '{"t":"_you","id":3}', 'third guest number'); await expect(g3, '{"t":"_peer","on":true}', 'third guest sees host');
await expect(host, '{"t":"_peer","on":true,"id":3}', 'host sees guest 3');
const all = JSON.stringify({ t: 's', to: 'everyone' });
host.send(all); for (const g of [guest, g2, g3]) await expect(g, all, 'host → every guest');
g3.send(small); await expect(host, '3' + small, 'guest 3 → host');
g2.send(small); await expect(host, '2' + small, 'guest 2 → host');
ok('three guests: host broadcasts to all, each guest is tagged');

const fourth = open('guest'); await fourth.ready;
await expect(fourth, '{"t":"_full"}', 'fourth guest'); await fourth.closed;
ok('a fourth guest is told _full');

g2.close(); await expect(host, '{"t":"_peer","on":false,"id":2}', 'host told guest 2 left');
const again = open('guest'); await again.ready;
await expect(again, '{"t":"_you","id":2}', 'freed number is reused'); await expect(again, '{"t":"_peer","on":true}', 'new guest sees host');
await expect(host, '{"t":"_peer","on":true,"id":2}', 'host sees new guest 2');
host.close();
for (const g of [guest, again, g3]) { await expect(g, '{"t":"_peer","on":false}', 'guest told host left'); await g.closed; }
ok('leaving is announced; numbers are reused; room closes when the host leaves');
console.log('all server checks passed');
process.exit(0);
