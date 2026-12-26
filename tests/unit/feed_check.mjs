/* P10.2: the feed against a made-up Binance: gaps, an order book out of step, silence, old news, a cut.
   And the arithmetic of the chart. Run by test_market.py. Prints OK, or fails with the first thing
   that is wrong. */
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';

/* Time in this check is ours, so that waiting costs nothing. now: Binance's time; ahead: how much
   this PC's clock is before it. */
let now = 1_800_000_000_000, ahead = 0, timers = [], ids = 0;
Date.now = () => now + ahead; performance.now = () => now - 1_700_000_000_000;
globalThis.setTimeout = (f, ms = 0) => { timers.push({ id: ++ids, at: now + ms, f }); return ids; };
globalThis.setInterval = (f, ms) => { timers.push({ id: ++ids, at: now + ms, f, every: ms }); return ids; };
globalThis.clearTimeout = globalThis.clearInterval = (id) => { timers = timers.filter((t) => t.id !== id); };
const settle = async () => { for (let i = 0; i < 60; i++) await Promise.resolve(); };
const wait = async (ms) => { const end = now + ms; for (;;) { await settle(); const t = timers.filter((x) => x.at <= end).sort((a, b) => a.at - b.at)[0]; if (!t) break; now = Math.max(now, t.at); if (t.every) t.at += t.every; else timers = timers.filter((x) => x !== t); t.f(); } now = end; await settle(); };

const start = now, trades = [], asked = []; let sockets = [], down = false, hang = false, bookId = 1000, late = 0, rise = 0, stale = 0, quick = false, older = 0, cap = Infinity;
/* One trade every 100 ms. Number, price and size follow from the time, so sums are known. */
const trade = (a) => ({ e: 'aggTrade', a, l: 3 * a, p: String(100 + (a % 6) / 10), q: String(1 + (a % 3)), T: start + (a - 50_000) * 100, m: a % 2 === 0 });
const newest = () => Math.min(cap, 50_000 + Math.floor((now - start) / 100));   /* cap: no trades from there on */
globalThis.fetch = async (url) => {
  asked.push(url); if (down) throw Error('down');
  const id = bookId; await new Promise((r) => setTimeout(r, hang ? 10e3 : 450));   /* live messages arrive while it waits */
  if (hang) throw Error('no answer');
  const q = new URL('http://x' + url).searchParams, path = url.split('?')[0].replace('/binance', ''); let j;
  if (path.endsWith('aggTrades')) { const to = newest() - 3, from = q.has('fromId') ? +q.get('fromId') : to - 999; j = []; for (let a = from; a <= to && j.length < 1000; a++) j.push(trade(a)); }   /* its answer lags behind */
  else if (path.endsWith('depth')) { if (stale > 0) stale--; j = { lastUpdateId: stale > 0 ? id - 500 : quick ? id : bookId - 5 * older, bids: side(-1), asks: side(1) }; }
  else if (path.endsWith('klines')) { const len = q.get('interval') === '1m' ? 6e4 : 3e5, t = Math.floor(now / len) * len; j = [[t - len, '1', '2', '1', '2', '0', 0, now - t < 8000 ? '20' : '30', 0, '0', '10'],   /* at first unfinished */
    [t, '2', '3', '2', '3', '0', 0, '40', 0, '0', '30']]; }
  else if (path.endsWith('ticker/24hr')) j = { priceChangePercent: '1.5', quoteVolume: '1000' };
  else throw Error('not asked for: ' + path);
  return { ok: true, json: async () => j };
};
/* 1,000 prices per side: the book is known from 98 to 102.1, or as far above as `rise` says */
const side = (d) => Array.from({ length: 1000 }, (_, i) => [((d < 0 ? 100 : 100.1) + rise + d * i / 500).toFixed(3), d < 0 ? '5' : '7']);
globalThis.WebSocket = class { constructor(url) { this.url = url; this.open = true; sockets.push(this); if (down) setTimeout(() => this.open && this.onclose?.()); } close() { this.open = false; } say(data) { if (this.open) this.onmessage?.({ data: JSON.stringify({ data: { ...data, E: now - late } }) }); } };

const { LiveFeed, Market } = await import(pathToFileURL(process.argv[2]));
const m = new Market('SOL'), said = []; const feed = new LiveFeed(m, (s, why) => said.push(why ? s + ': ' + why : s));
const sock = (name) => sockets.filter((s) => s.open).find((s) => s.url.includes('/' + name + '/'));
assert.ok(sockets.every((s) => s.url.startsWith('wss://fstream.binance.com/')));
let sent = 0, skip = new Set(), mute = false, book = 0, breakAt = 60, noTrades = false, once = [];
const run = async (ms) => { for (let i = 0; i < ms / 100; i++) { await wait(100); if (down || mute) { sent = newest(); continue; }
  for (; sent < newest();) { const a = ++sent; if (a > 50_000 && !skip.has(a) && !noTrades) sock('market')?.say(trade(a)); }
  sock('market')?.say({ e: 'markPriceUpdate', r: '0.0001', T: start + 36e5 }); if (i % 10 === 9) sock('market')?.say({ e: '24hrTicker', P: '1.5', q: '1000', c: '1', L: 3 * sent });
  const pu = bookId; bookId += 5; sock('public')?.say({ e: 'depthUpdate', E: now, U: pu + 1, u: bookId, pu: book++ === breakAt ? pu - 1 : pu, b: [['99.8', String(book)], ['99.7', '0'], ['97', '1'], ...once], a: [] }); once = []; } };
sent = newest();
const sum = (from, to) => { let b = 0, s = 0; for (let a = from; a <= to; a++) { const x = trade(a); if (x.m) s += x.p * x.q; else b += x.p * x.q; } return [b, s]; };
const whole = (t) => { const bars = m.s5.filter((x) => x.t >= t && x.t < t + 6e4); assert.equal(bars.length, 12); const first = 50_000 + (t - start) / 100, [b, s] = sum(first, first + 599); assert.ok(Math.abs(bars.reduce((n, x) => n + x.b, 0) - b) < 1e-6, 'bought'); assert.ok(Math.abs(bars.reduce((n, x) => n + x.s, 0) - s) < 1e-6, 'sold');
  for (const [i, x] of bars.entries()) { const p = Array.from({ length: 50 }, (_, k) => +trade(first + i * 50 + k).p); assert.deepEqual([x.o, x.h, x.l, x.c], [p[0], Math.max(...p), Math.min(...p), p[49]]); } };
/* What was traded at each price adds up to what the candles say. */
const adds = () => { let a = 0, b = 0; for (const [, [x, y]] of m.prof) { a += x; b += y; } const c = m.s5.reduce((n, x) => [n[0] + x.b, n[1] + x.s], [0, 0]); assert.ok(Math.abs(a - c[0]) < 1e-3 && Math.abs(b - c[1]) < 1e-3, 'traded at a price'); };
const minute = () => Math.ceil((now - start) / 6e4) * 6e4 + start;

/* It says "live" once, when everything is there, and a full minute adds up. A candle that was loaded
   too early is finished later, and a live one is never replaced by an older look at it. */
stale = 1; await run(3000); assert.deepEqual(said, ['live']); assert.ok(m.bookOk && m.fund === 0.0001 && m.next === start + 36e5 && m.chg === 1.5);
/* The map holds what waits within 1% of the price. */
m.sample(now); { const c = [...m.cols.values()].at(-1), [b, a] = m.best(), mid = (a + b) / 2; let sum = 0; for (const s of [m.bids, m.asks]) for (const [p, q] of s) if (Math.abs(p / mid - 1) < 0.0099) sum += p * q; const got = c.a.reduce((n, x) => n + x, 0) / c.n; assert.ok(got > sum && got < sum * 1.03, got + ' is not a little more than ' + sum); }
/* Changes go into the book, an amount of 0 takes a price out, and only what the snapshot reaches is known. */
const bookIs = () => assert.deepEqual([m.bids.get(99.8), m.bids.has(99.7), m.bids.get(99.9), m.asks.get(100.1)], [book, false, 5, 7]);
bookIs(); assert.deepEqual([m.knows(98), m.knows(97), m.knows(102.2)], [false, false, false]); assert.ok(m.knows(98.01) && m.knows(102));
/* A forced close is told with its side. The price in the header follows the trades. */
sock('market').say({ e: 'forceOrder', o: { T: now, ap: '99', p: '90', z: '2', S: 'SELL' } });
assert.deepEqual(m.liqs, [{ T: now, p: 99, usd: 198, sell: true, liq: true }]); assert.equal(m.last, +trade(sent).p);
assert.deepEqual(m.m5.map((b) => [(b.t - start) / 3e5, b.o, b.h, b.l, b.c, b.b, b.s]), [[-1, 1, 2, 1, 2, 10, 10], [0, 2, 3, 2, 3, 30, 10]]);
const early = m.m1.find((b) => b.t === start - 6e4); assert.equal(early.b + early.s, 20);
sock('market').say({ e: 'kline', k: { i: '1m', t: start, o: '2', h: '3', l: '2', c: '3', q: '45', Q: '31' } });
await run(20e3); const full = m.m1.map((b) => [b.t - start, b.b, b.s]); assert.deepEqual(full, [[-6e4, 10, 20], [0, 31, 14]]);
let t = minute(); await run(t + 61e3 - now); whole(t); whole(t - 6e4); adds();
/* Trades that never arrive over the live connection are asked for. */
t = minute(); for (let a = 0; a < 40; a++) skip.add(50_000 + (t - start) / 100 + 200 + a);
await run(t + 61e3 - now); whole(t); adds(); assert.deepEqual(said, ['live']);
/* A change of the book is lost: from there on it isn't used, and a new snapshot is asked for. One that is
   too old, or a loss while it is under way, is noticed as well. */
const noBook2 = async () => { breakAt = book + 2; for (let i = 0; i < 20 && m.bookOk; i++) await run(100); assert.equal(m.bookOk, false); };
const books = () => asked.filter((u) => u.includes('/depth')).length, noBook = async () => { for (let i = 0; i < 20 && m.bookOk; i++) await run(100); assert.equal(m.bookOk, false); };
for (const old of [0, 2]) { const n = books(), was = book; breakAt = book + 5; stale = old; await noBook(); assert.ok(m.bids.get(99.8) <= was + 5 && !m.knows(100)); await run(8e3); bookIs(); assert.equal(books() - n, old || 1); }
{ const n = books(); breakAt = book + 5; await noBook(); breakAt = book + 2; quick = true; await run(8e3); bookIs(); assert.equal(books() - n, 2); quick = false; }
/* What changes while the snapshot is under way is put on top of it. */
quick = true; breakAt = book + 5; await noBook(); once = [['99.5', '77']]; await run(3e3); bookIs(); assert.equal(m.bids.get(99.5), 77); quick = false;
/* Nobody answers when the book is asked for: an old one isn't shown for long. */
hang = true; breakAt = book + 5; await noBook(); await run(12e3); assert.equal(said.at(-1), 'none: no order book'); hang = false; await run(30e3); assert.equal(said.at(-1), 'live'); said.splice(1);
/* The price leaves the known part: the page asks for more, and the book stays there meanwhile. */
{ const n = books(); await run(5e3); assert.equal(books(), n); rise = 1; m.last = 101.6; assert.ok(m.leaving()); m.trade = (f => function (T, p, q, s) { f.call(this, T, p + 1, q, s); })(m.trade);
  await run(100); assert.equal(m.bookOk, true); await run(3e3); assert.ok(m.bookOk && books() > n && m.knows(103) && !m.knows(98.5)); delete m.trade; rise = 0; await run(9e3); assert.ok(m.knows(98.5)); }
assert.deepEqual(said, ['live']);
/* Cut: it says so at once, tries again without hammering, and the minutes of the cut are whole afterwards.
   What was there before stays. */
const first = m.s5[0].t; const cut = () => { for (const s of sockets) if (s.open) s.onclose?.(); };
t = minute(); await run(t + 20e3 - now); down = true; const before = asked.length; cut();
assert.match(said.at(-1), /^none/); assert.equal(m.bookOk, false);
await run(30e3); assert.ok(said.slice(1).every((s) => s.startsWith('none'))); assert.ok(sockets.length < 22 && asked.length - before < 30, 'hammering');
down = false; await run(25e3); assert.equal(said.at(-1), 'live'); await run(Math.max(0, t + 121e3 - now)); whole(t); whole(t + 6e4); assert.equal(m.s5[0].t, first);
/* So long that not all of it can be loaded: it starts anew, and never adds up two parts with a hole between. */
down = true; cut(); await run(1500e3); const old = sockets.length; down = false; while (sockets.length === old) await run(100); sock('market').say({ e: 'forceOrder', o: { T: now, ap: '99', p: '90', z: '2', S: 'BUY' } }); await run(40e3); assert.equal(said.at(-1), 'live'); assert.ok(m.tape.some((e) => e.liq && !e.sell) && m.tape.every((e, i) => !i || e.T >= m.tape[i - 1].T)); assert.ok(m.s5[0].t > first); adds(); t = minute(); await run(t + 61e3 - now); whole(t);
/* Snapshots that are always a little older than the newest change: the next one fits, because the
   changes are kept. If none ever fits, it says so. */
for (older of [2, 10, 25]) { cut(); await run(25e3); assert.equal(said.at(-1), 'live', older + ' changes older'); bookIs(); await noBook2(); await run(8e3); bookIs(); await run(61e3); }
older = 1e6; cut(); const none = said.length; await run(15e3); assert.deepEqual([...new Set(said.slice(none))], ['none: no order book']); older = 0; await run(60e3); assert.equal(said.at(-1), 'live'); await run(61e3);
/* Open but silent */
mute = true; await run(11e3); assert.equal(said.at(-1), 'none: silent or late'); mute = false; await run(25e3); assert.equal(said.at(-1), 'live');
/* The news gets older and older */
for (let i = 0; i < 12; i++) { late += 1000; await run(1000); } assert.equal(said.at(-1), 'none: silent or late'); late = 0; await run(25e3); assert.equal(said.at(-1), 'live');
/* This PC's clock jumps: after a new start the time is right again. */
for (const jump of [5e3, 30e3, -30e3]) { ahead = jump; await run(45e3); assert.equal(said.at(-1), 'live'); assert.ok(Math.abs(m.now() - now) < 100); }
/* No trades for a while is fine if the ticker names no new one. Trades that don't arrive are not. */
sock('market').say(trade(sent - 50)); const quiet = said.length; for (let i = 0; i < 20; i++) { await wait(1000); sock('market').say({ e: '24hrTicker', P: '1', q: '1', c: '1', L: 3 * sent }); sock('public').say({ e: 'depthUpdate', U: bookId + 1, u: bookId + 5, pu: bookId, b: [], a: [] }); bookId += 5; } assert.equal(said.length, quiet);
sent = newest(); await run(3e3); noTrades = true; await run(12e3); assert.equal(said.at(-1), 'none: trades are missing'); noTrades = false; await run(40e3); assert.equal(said.at(-1), 'live');
/* A number that never comes as a trade: one new start, not one after the other. */
const odd = said.length; cap = sent;
for (let i = 0; i < 60; i++) { await wait(1000); sock('market')?.say({ e: '24hrTicker', P: '1', q: '1', c: '1', L: 3 * cap + 1 }); sock('public')?.say({ e: 'depthUpdate', U: bookId + 1, u: bookId + 5, pu: bookId, b: [], a: [] }); bookId += 5; }
assert.deepEqual(said.slice(odd), ['none: trades are missing', 'live']); cap = Infinity; sent = newest(); await run(61e3);
/* One is missing, and nobody answers when it is asked for. */
skip.add(sent + 5); hang = true; await run(12e3); assert.equal(said.at(-1), 'none: trades are missing'); hang = false; await run(40e3); assert.equal(said.at(-1), 'live');
/* A connection that drops again and again gets longer and longer pauses. */
{ await run(61e3); const n = asked.length; for (let i = 0; i < 60; i++) { await run(1000); if (said.at(-1) === 'live') cut(); } assert.ok(asked.length - n < 60, 'hammering: ' + (asked.length - n)); await run(30e3); assert.equal(said.at(-1), 'live'); }
/* Stopped: nothing goes on */
feed.stop(); const n = said.length, q = asked.length; await run(30e3); assert.equal(said.length, n); assert.equal(asked.length, q);

/* The arithmetic of the chart: times and prices there and back, on the candles that were just made. */
const { AHEAD, ema, stop, visible, ladder, lastMinute, money, near, scale, span } = await import(new URL('scale.mjs', pathToFileURL(process.argv[2])));
const close = (a, b, e = 1e-6) => assert.ok(Math.abs(a - b) < e, a + ' is not ' + b);
{ const list = m.s5.slice(-120), s = scale(list, 120, 5000, 610, 22, 420, m.base, null), b = list.at(-1);
  close(s.X(b.t) + (AHEAD + 1) * s.bw, 610); close(s.time(s.X(b.t)), b.t); close(s.price(s.Y(100.3)), 100.3); assert.ok(s.Y(100.4) < s.Y(100.3) && s.X(b.t) > s.X(list[0].t));
  for (const x of list) assert.ok(s.Y(x.h) >= 22 && s.Y(x.l) <= 442);
  for (const p of [100, 100.3, 100.55]) { const r = s.row(p + s.step * 1e-6); assert.ok(s.low(r) <= p + 1e-9 && p < s.low(r) + s.step); assert.ok(s.Y(p) <= 22 + (r + 1) * s.rh + 1e-6 && s.Y(p) >= 22 + r * s.rh - 1e-6); } assert.deepEqual([s.row(1), s.row(1e6)], [-1, -1]);
  /* The range stands still for a new candle inside it, moves for one outside, and is made anew for another length. */
  const more = (h) => [...list, { ...b, t: b.t + 5000, h }]; assert.equal(scale(more(b.h), 120, 5000, 610, 22, 420, m.base, s.view).view, s.view);
  const high = scale(more(103), 120, 5000, 610, 22, 420, m.base, s.view); assert.notEqual(high.view, s.view); assert.ok(high.Y(103) >= 22); assert.notEqual(scale(list, 60, 5000, 610, 22, 420, m.base, s.view).view, s.view);
  /* The candles fill the height, whatever the prices are, and the range doesn't jump from one look to the next. */
  for (const h of [1, 1.3, 2.1, 3.7, 5.2, 9, 47, 333]) for (const ph of [150, 300, 420, 700]) { const l = [{ t: 0, l: 100 - h / 3, h: 100 + h / 3 }, { t: 1, l: 100, h: 100 + h }], a = scale(l, 9, 1, 500, 22, ph, 0.01, null); assert.ok(a.Y(100 - h / 3) - a.Y(100 + h) > ph * 0.55, h + ' in ' + ph); assert.ok(a.Y(100 + h) >= 22 && a.Y(100 - h / 3) <= 22 + ph); assert.equal(scale(l, 9, 1, 500, 22, ph, 0.01, a.view).view, a.view); }
  /* Looking back: never past what is loaded, and back at the newest it follows again. */
  const t = (i) => list[i].t; assert.equal(stop(list, 40, t(60) + 7), t(60) + 7); assert.equal(stop(list, 40, 0), t(39)); assert.equal(stop(list, 40, t(119)), null); assert.equal(stop(list, 500, 0), null);
  assert.deepEqual(visible(list, 3, t(60) + 7).map((x) => x.t), [t(58), t(59), t(60)]); assert.deepEqual(visible(list, 3, null), list.slice(-3));
  { const back = scale(visible(list, 40, t(60) + 7), 40, 5000, 610, 22, 420, m.base, null, t(60) + 7); close(back.X(t(60) + 7) + (AHEAD + 1) * back.bw, 610); }
  assert.deepEqual(ema([1, 2, 3, 5].map((c) => ({ c })), 3), [null, null, 2.25, 3.625]);
  /* The ladder: every known order and every trade once, and nothing where the book isn't known */
  const k = { bids: new Map([[100, 2], [99.99, 1]]), asks: new Map([[100.1, 3], [100.55, 9]]), prof: m.prof, base: m.base, knows: (p) => p < 100.5 }, l = ladder(k, s), all = (a) => a.reduce((n, x) => n + x, 0), total = m.s5.reduce((n, x) => n + x.b + x.s, 0);
  close(l.wait[s.row(100.1 + 1e-6)], 300.3); assert.equal(l.wait[s.row(100.55 + 1e-6)], null); close(all(l.done.flat()), total, 1e-3); }
close(near({ bids: new Map([[100, 1], [99.95, 1], [99.5, 5]]), asks: new Map([[100.1, 1], [102, 5]]), best: () => [100, 100.1], knows: () => true })[0], 199.95);
assert.equal(near({ bids: new Map(), asks: new Map(), best: () => [100, 100.1], knows: (p) => p > 99.96 }), null);
/* Trades of the same moment and side are one, and big from a certain size on. */
{ const k = new Market('SOL'); k.base = 0.1; k.trade(now, 100, 400, false); assert.equal(k.bigs.length, 0); k.trade(now, 100, 200, false); k.trade(now, 100, 1, true); assert.deepEqual(k.bigs.map((e) => [e.usd, e.sell]), [[60e3, false]]); assert.equal(k.tape.length, 2); }
{ const s5 = Array.from({ length: 20 }, (_, i) => ({ t: i * 5000, b: 5, s: 10 })); assert.deepEqual(lastMinute(s5, 100e3), [60, 120]); assert.deepEqual(lastMinute(s5, 97.5e3), [62.5, 125]); assert.deepEqual(lastMinute(s5, 500e3), [0, 0]); }
assert.deepEqual([money(0), money(-1234), money(56789), money(1.5e6), money(2.5e9), span(5000), span(90e3), span(3600e3), span(3720e3)], ['$0', '−$1.2K', '$57K', '$1.50M', '$2.50B', '5 sec', '1 min 30 sec', '1 h', '1 h 2 min']);
console.log('OK');
