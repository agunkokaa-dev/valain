/* P10.2: the feed against a made-up Binance: gaps, an order book out of step, silence, a cut.
   Run by test_market.py. Prints OK, or fails with the first thing that is wrong. */
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';

/* Time in this check is ours, so that waiting costs nothing. */
let now = 1_800_000_000_000, timers = [], ids = 0;
Date.now = () => now;
globalThis.setTimeout = (f, ms = 0) => { timers.push({ id: ++ids, at: now + ms, f }); return ids; };
globalThis.setInterval = (f, ms) => { timers.push({ id: ++ids, at: now + ms, f, every: ms }); return ids; };
globalThis.clearTimeout = globalThis.clearInterval = (id) => { timers = timers.filter((t) => t.id !== id); };
const settle = async () => { for (let i = 0; i < 60; i++) await Promise.resolve(); };
const wait = async (ms) => { const end = now + ms; for (;;) { await settle(); const t = timers.filter((x) => x.at <= end).sort((a, b) => a.at - b.at)[0]; if (!t) break; now = Math.max(now, t.at); if (t.every) t.at += t.every; else timers = timers.filter((x) => x !== t); t.f(); } now = end; await settle(); };

const start = now, trades = [], asked = []; let sockets = [], down = false, bookId = 1000;
/* One trade every 100 ms. Number, price and size follow from the time, so sums are known. */
const trade = (a) => ({ e: 'aggTrade', a, p: String(100 + (a % 7) / 10), q: String(1 + (a % 3)), T: start + (a - 50_000) * 100, m: a % 2 === 0 });
const newest = () => 50_000 + Math.floor((now - start) / 100);
globalThis.fetch = async (url) => {
  asked.push(url); if (down) throw Error('down');
  await new Promise((r) => setTimeout(r, 450));   /* live messages arrive while it waits */
  const q = new URL('http://x' + url).searchParams, path = url.split('?')[0].replace('/binance', ''); let j;
  if (path.endsWith('aggTrades')) { const to = newest() - 3, from = q.has('fromId') ? +q.get('fromId') : to - 999; j = []; for (let a = from; a <= to && j.length < 1000; a++) j.push(trade(a)); }   /* its answer lags behind */
  else if (path.endsWith('depth')) j = { lastUpdateId: bookId, bids: [['100.0', '5'], ['99.9', '6']], asks: [['100.1', '7'], ['100.2', '8']] };
  else if (path.endsWith('klines')) { const len = q.get('interval') === '1m' ? 6e4 : 3e5, t = Math.floor(now / len) * len; j = [[t - len, '1', '2', '1', '2', '0', 0, now - t < 8000 ? '20' : '30', 0, '0', '10'],   /* at first unfinished */
    [t, '2', '3', '2', '3', '0', 0, '40', 0, '0', '30']]; }
  else if (path.endsWith('ticker/24hr')) j = { priceChangePercent: '1.5', quoteVolume: '1000' };
  else throw Error('not asked for: ' + path);
  return { ok: true, json: async () => j };
};
globalThis.WebSocket = class { constructor(url) { this.url = url; this.open = true; sockets.push(this); if (down) setTimeout(() => this.open && this.onclose?.()); } close() { this.open = false; } say(data) { if (this.open) this.onmessage?.({ data: JSON.stringify({ data }) }); } };

const { LiveFeed, Market } = await import(pathToFileURL(process.argv[2]));
const m = new Market('SOL'), said = []; const feed = new LiveFeed(m, (s, why) => said.push(why ? s + ': ' + why : s));
const sock = (name) => sockets.filter((s) => s.open).find((s) => s.url.includes('/' + name + '/'));
assert.ok(sockets.every((s) => s.url.startsWith('wss://fstream.binance.com/')));
let sent = 0, skip = new Set(), mute = false, book = 0;
const run = async (ms) => { for (let i = 0; i < ms / 100; i++) { await wait(100); if (down || mute) { sent = newest(); continue; }
  for (; sent < newest();) { const a = ++sent; if (a > 50_000 && !skip.has(a)) sock('market')?.say(trade(a)); }
  sock('market')?.say({ e: 'markPriceUpdate', r: '0.0001', T: start + 36e5 });
  const pu = bookId; bookId += 5; sock('public')?.say({ e: 'depthUpdate', E: now, U: pu + 1, u: bookId, pu: book++ === 60 ? pu - 1 : pu, b: [['99.8', String(book)]], a: [] }); } };
sent = newest();
const sum = (from, to) => { let b = 0, s = 0; for (let a = from; a <= to; a++) { const x = trade(a); if (x.m) s += x.p * x.q; else b += x.p * x.q; } return [b, s]; };
const whole = (t) => { const bars = m.s5.filter((x) => x.t >= t && x.t < t + 6e4); assert.equal(bars.length, 12); const first = 50_000 + (t - start) / 100, [b, s] = sum(first, first + 599); assert.ok(Math.abs(bars.reduce((n, x) => n + x.b, 0) - b) < 1e-6, 'bought'); assert.ok(Math.abs(bars.reduce((n, x) => n + x.s, 0) - s) < 1e-6, 'sold'); };
const minute = () => Math.ceil((now - start) / 6e4) * 6e4 + start;

/* It says "live" once, when everything is there, and a full minute adds up. A candle that was loaded
   too early is finished later, and a live one is never replaced by an older look at it. */
await run(3000); assert.deepEqual(said, ['live']); assert.ok(m.bookOk && m.fund === 0.0001 && m.chg === 1.5);
const early = m.m1.find((b) => b.t === start - 6e4); assert.equal(early.b + early.s, 20);
sock('market').say({ e: 'kline', k: { i: '1m', t: start, o: '2', h: '3', l: '2', c: '3', q: '45', Q: '31' } });
await run(20e3); const full = m.m1.map((b) => [b.t - start, b.b + b.s]); assert.deepEqual(full, [[-6e4, 30], [0, 45]]);
let t = minute(); await run(t + 61e3 - now); whole(t); whole(t - 6e4);
/* Trades that never arrive over the live connection are asked for. */
t = minute(); for (let a = 0; a < 40; a++) skip.add(50_000 + (t - start) / 100 + 200 + a);
await run(t + 61e3 - now); whole(t); assert.deepEqual(said, ['live']);
/* The changed book: the message with a wrong "pu" was not applied to a broken book. */
assert.ok(asked.filter((u) => u.includes('/depth')).length >= 2 && m.bookOk && m.bids.get(100) === 5);
/* Cut: it says so at once, tries again without hammering, and the minutes of the cut are whole afterwards. */
t = minute(); await run(t + 20e3 - now); down = true; const before = asked.length; for (const s of sockets) if (s.open) s.onclose?.();
assert.match(said.at(-1), /^none/); assert.equal(m.bookOk, false);
await run(30e3); assert.ok(said.slice(1).every((s) => s.startsWith('none'))); assert.ok(sockets.length < 22 && asked.length - before < 30, 'hammering');
down = false; await run(25e3); assert.equal(said.at(-1), 'live'); await run(Math.max(0, t + 121e3 - now)); whole(t); whole(t + 6e4);
/* Open but silent */
mute = true; await run(11e3); assert.equal(said.at(-1), 'none: silent'); mute = false; await run(25e3); assert.equal(said.at(-1), 'live');
/* Stopped: nothing goes on */
feed.stop(); const n = said.length, q = asked.length; await run(30e3); assert.equal(said.length, n); assert.equal(asked.length, q);
console.log('OK');
