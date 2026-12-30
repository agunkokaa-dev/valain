/* P10.30, P10.31: runs the script of briefing.html in a stand-in for the browser (browser.mjs), with a made-up Binance and a clock of its own. And that of live.html, which takes over what a button of the briefing hands on.
   Run by test_briefing_page.py. Whether the arithmetic and the words are right is in test_briefing.py: here the page must say the same as briefing.mjs. Prints OK, or fails with the first thing that is wrong. */
import assert from 'node:assert/strict';
import { join } from 'node:path';
import { browser } from './browser.mjs';

const [folder, tmp] = process.argv.slice(2), H = 3600e3, FRESH = Date.UTC(2027, 0, 1), real = setTimeout, rest = (ms = 20) => new Promise((r) => real(r, ms));

/* Time is ours, so waiting costs nothing, and what was missed isn't made up for. */
let now, timers = [], ids = 0; Date.now = () => now; performance.now = () => now - 1.7e12;
const later = (f, ms = 0, every) => { timers.push({ id: ids += 1, at: now + ms, f, every }); return ids; }, settle = async () => { for (let i = 0; i < 80; i += 1) await Promise.resolve(); };
const pass = async (ms) => { const to = now + ms; for (;;) { await settle(); const t = timers.filter((x) => x.at <= to).sort((a, b) => a.at - b.at)[0]; if (!t) break; now = Math.max(now, t.at); if (t.every) t.at = now + t.every; else timers = timers.filter((x) => x !== t); t.f(); } now = to; await settle(); };

/* A made-up Binance. down: which questions it doesn't answer. held: answers that wait. flat, behind: a price that never moves, and hours that are old. ahead: how far the clock of this PC is ahead of Binance's. */
const down = new Set(), base = { BTC: 100000, ETH: 4000, SOL: 200, WIF: 2 }; let held = null, flat = false, behind = 0, ahead = 0, asked = [];
const true_ = () => now - ahead;
const price = (coin, t) => flat ? base[coin] : base[coin] * (1 + (coin === 'SOL' ? -.08 : .06) * Math.sin(t / H / 300) + .004 * Math.sin(t / H / 2)), rate = (coin, t) => flat ? .0001 : (coin === 'SOL' ? -1 : 1) * (.0001 + .00005 * Math.sin(t / H / 40));
const candles = (coin, from, to, len) => Array.from({ length: Math.floor(to / len) - Math.ceil(from / len) + 1 }, (_, i) => { const t = Math.ceil(from / len) * len + i * len, o = price(coin, t), c = price(coin, t + len), v = 1000 + 400 * Math.sin(t / H); return [t, String(o), String(Math.max(o, c)), String(Math.min(o, c)), String(c), String(v), t + len - 1, String(v * c), 9, String(v / 2), String(v * c * (.5 + .1 * Math.sin(t / H / 3)))]; });
const kind = (url) => url.includes('interval=1h') ? 'hours' : url.includes('fundingRate') ? 'paid' : url.startsWith('/binance') ? 'live' : url;
const answer = (url) => {
  const q = new URL('http://x' + url).searchParams, coin = q.get('symbol')?.replace('USDT', ''), path = url.split('?')[0].split('/').pop(), start = Number(q.get('startTime'));
  if (path === 'ideas') return { ideas: [], tries: 40, made_up: 0, without: 6, lost: 0 };
  if (path === 'backup') return { folder: '', logs: [], problems: [] };
  if (path === 'klines' && start) return candles(coin, start, true_() - behind, H);
  if (path === 'fundingRate') return Array.from({ length: Math.floor(true_() / 8 / H) - Math.ceil(start / 8 / H) + 1 }, (_, i) => { const t = (Math.ceil(start / 8 / H) + i) * 8 * H; return { symbol: coin + 'USDT', fundingTime: t + 7, fundingRate: String(rate(coin, t)) }; });
  const p = price(coin, true_()), tick = p / 1e5, side = (d) => Array.from({ length: 1000 }, (_, i) => [String(p + d * (i + 1) * tick), String((d > 0 && i > 200 && i < 300 ? 900 : 100) / p)]);
  if (path === 'klines') { const len = q.get('interval') === '5m' ? 300e3 : 60e3; return candles(coin, true_() - Number(q.get('limit')) * len, true_(), len); }
  if (path === 'depth') return { lastUpdateId: 1000, bids: side(-1), asks: side(1) };
  if (path === 'aggTrades') return [{ a: 7, l: 7, p: String(p), q: '1', T: true_() - 1000, m: true }];
  if (path === '24hr') return { priceChangePercent: '1.5', quoteVolume: '1000' };
  throw new Error('not asked for: ' + url);
};
const fetched = async (url) => { asked.push(url); const what = kind(url), sent = answer(url); if (held && what !== 'live') await new Promise((r) => held.push(r)); return down.has(what) ? { ok: false, json: async () => ({ msg: 'no connection to Binance: TimeoutError' }) } : { ok: true, json: async () => sent }; };

let nth = 0, b;
const open = async (at, file = 'briefing.html', before = () => {}) => {
  now = at; timers = []; asked = []; b = browser(folder, file, join(tmp, 'page' + (nth += 1)), '');
  Object.assign(globalThis, { fetch: fetched, setTimeout: later, setInterval: (f, ms) => later(f, ms, ms), requestAnimationFrame() {} }); globalThis.clearTimeout = globalThis.clearInterval = (id) => { timers = timers.filter((t) => t.id !== id); };
  /* As in a browser, moving the ends of a slider moves its value too */
  const slider = b.$('hour'); if (slider) { let v = 672, min = 0; Object.defineProperties(slider, { min: { get: () => min, set(to) { min = Number(to); v = Math.max(min, v); } }, value: { get: () => String(v), set(to) { v = Math.max(min, Number(to)); } } }); }
  before(b); b.start(); await rest(150); await settle(); return b;
};
/* The live messages: the order book moves on, and so do the candles. */
let book; const say_ = (name, data) => b.sockets.filter((s) => s.url.includes('/' + name + '/')).at(-1).onmessage?.({ data: JSON.stringify({ data: { E: true_(), ...data } }) }), beat = () => { say_('public', { e: 'depthUpdate', U: book, u: book, pu: book - 1, b: [], a: [] }); book += 1; const t = Math.floor(true_() / 300e3) * 300e3; for (const [t_, o, h, l, c, , , q, , , Q] of candles(coin(), t - 300e3, t, 300e3)) say_('market', { e: 'kline', k: { i: '5m', t: t_, o, h, l, c, q, Q, L: 7 } }); };
const connect = async () => { book = 1000; for (let i = 0; i < 4; i += 1) { beat(); await pass(500); } assert.equal(b.said('status'), 'Live'); }, alive = async (ms) => { for (let i = 0; i < ms; i += 5000) { beat(); await pass(5000); } };
const coin = () => b.$('coins').children.find((x) => x.kept['aria-pressed'] === 'true').textContent, weeks = ['trend', 'mood', 'crowd'], all = [...weeks, 'push', 'jump'], of = (what) => asked.filter((url) => kind(url) === what), usable = () => all.map((k) => !b.$('use-' + k).disabled), said = () => all.map((k) => b.said('say-' + k)), press = (coin) => b.$('coins').children.find((x) => x.textContent === coin).onclick(), start = (url) => Number(new URL('http://x' + url).searchParams.get('startTime'));

/* ---------- before 2027 ---------- */
await open(Date.UTC(2026, 11, 30, 10, 20));
const { clock } = await import('file:///' + join(tmp, 'page1', 'static', 'page.mjs').replaceAll('\\', '/')), m = await import('file:///' + join(tmp, 'page1', 'static', 'briefing.mjs').replaceAll('\\', '/')), { total, badge } = await import('file:///' + join(tmp, 'page1', 'static', 'words.mjs').replaceAll('\\', '/'));
assert.deepEqual([b.said('say-push'), b.said('say-jump'), b.seen('hours'), b.said('asof')], ['Connecting to Binance.', 'Connecting to Binance.', false, '']);
await connect(); await alive(180e3); assert.deepEqual([of('hours'), of('paid')], [[], []], 'an hour from before 2027 was asked for');
for (const k of weeks) { assert.equal(b.said('say-' + k), m.trend([]).none); assert.ok(b.said('say-' + k).includes('29 January 2027')); assert.ok(b.$('say-' + k).className.split(' ').includes('no') && !b.$('say-' + k).className.includes('bad')); assert.equal(b.said('off-' + k), 'An idea needs an answer first.'); }
/* Questions 4 and 5 work at once, and the slider then has the hours of question 4 only */
assert.ok(said().slice(3).every((s) => /(last hour|orders wait|stands out)/.test(s)), String(said())); assert.deepEqual([b.seen('hours'), b.$('hour').min, b.said('asof')], [true, 649, '']); assert.equal(b.said('total'), total({ tries: 40, without: 6 }) + ' Each test of an idea adds at least one try.');
b.$('hour').value = '649'; b.$('hour').oninput(); assert.ok(b.said('read-push').startsWith(clock(Date.UTC(2026, 11, 29, 11)) + ': the price was ')); assert.equal(b.said('read-trend'), '');
/* The page stays open into the new year: it asks, for nothing older */
now = FRESH + 30e3; await pass(31e3); assert.deepEqual([of('hours').map(start), of('paid').map(start)], [[FRESH], [FRESH]]); assert.equal(b.said('say-trend'), m.trend([]).none);

/* ---------- made-up hours ---------- */
const NOON = Date.UTC(2027, 1, 20, 14, 20), hour = NOON - 20 * 60e3, bars = (coin, at = hour) => m.hours(candles(coin, m.from(at), at, H)), rates = (coin) => m.rates(answer('/binance/fapi/v1/fundingRate?symbol=' + coin + 'USDT&startTime=' + m.paidFrom(NOON)));
const right = (coin, at = hour) => { const w = [m.trend(bars(coin, at), at), m.mood(bars(coin, at), at), m.crowd(rates(coin), at)]; weeks.forEach((k, i) => { assert.equal(b.said('say-' + k), w[i].say); assert.ok(w[i].say); assert.equal(b.said('more-' + k), [w[i].text, w[i].more].filter(Boolean).join(' ')); }); return w; };
await open(NOON); let [trend, mood, crowd] = right('BTC'); assert.deepEqual(usable(), [true, true, true, false, false]); assert.deepEqual(weeks.map((k) => b.said('off-' + k)), ['', '', '']);
assert.deepEqual([...of('hours'), ...of('paid')], ['/binance/fapi/v1/klines?symbol=BTCUSDT&interval=1h&startTime=' + m.from(NOON) + '&limit=1500', '/binance/fapi/v1/fundingRate?symbol=BTCUSDT&startTime=' + m.paidFrom(NOON) + '&limit=1000']); assert.equal(b.said('asof'), 'As of ' + clock(hour).slice(-5));
await connect(); const live = [m.push(answer('/x/klines?symbol=BTCUSDT&interval=5m&limit=300').map((k) => ({ t: k[0], o: +k[1], c: +k[4], b: +k[10], s: k[7] - k[10] })), now)]; assert.deepEqual([b.said('say-push'), b.said('more-push')], [live[0].say, live[0].more]);
assert.ok(b.said('say-jump').startsWith('Many sell orders wait 0.2') && b.said('read-jump').startsWith('Violet: ') && b.said('closes').endsWith(': 0 longs and 0 shorts.'), b.said('say-jump') + b.said('closes')); assert.deepEqual([b.said('off-push').startsWith('Not yet. '), b.said('off-jump').startsWith('Can’t be tested. ')], [true, true]);
/* Every picture says in words what it shows. The largest step is marked. */
for (const id of ['trend', 'mood', 'crowd', 'push', 'sum', 'jump']) { const svg = b.$('pic-' + id).querySelector('svg'); assert.equal(svg.kept.role, 'img'); assert.ok(svg.kept['aria-label'].length > 60 && !/NaN|undefined|null/.test(svg.kept['aria-label'] + svg.children.map((p) => p.kept.d).join('')), svg.kept['aria-label']); } assert.ok(b.$('pic-jump').querySelector('svg').children.some((p) => p.kept.class === 'largest'));
const marks = (id) => b.$('pic-' + id).all().filter((p) => p.className === 'mark').map((p) => p.textContent); assert.deepEqual([marks('crowd'), marks('jump')], [['+0.02%', '0%', '−0.02%'], ['+0.5%', 'the price', '−0.5%']]); assert.ok(b.$('pic-mood').all().filter((p) => p.className === 'corner on').map((p) => p.textContent).join() === mood.name);
/* A picture is right if each point stands where the scale beside it says. Above is more. */
const drawn = (id, name) => b.$('pic-' + id).querySelector('svg').children.find((p) => p.kept.class === name).kept.d, numbers = (d) => d.match(/-?[\d.]+/g).map(Number), top = (id) => parseFloat(marks(id)[0]) / 100;
const stands = (id, line) => { const at = numbers(drawn(id, 'told')), known = line.map((v, i) => [i / (line.length - 1) * 1000, v]).filter(([, v]) => v !== null); assert.equal(at.length, known.length * 2); known.forEach(([x, v], i) => assert.ok(Math.abs(at[2 * i] - x) < .06 && Math.abs(at[2 * i + 1] - (500 - v / top(id) * 500)) < .06, id + ' is wrong at ' + i)); };
stands('trend', trend.line); stands('crowd', crowd.line); stands('push', live[0].line.map((p) => p.move)); stands('sum', live[0].line.map((p) => p.sum));
{ const [, high, , low] = numbers(drawn('crowd', 'band')), y = (v) => 500 - v / top('crowd') * 500; assert.ok(Math.abs(high - y(crowd.usual.high)) < .06 && Math.abs(low - y(crowd.usual.low)) < .06 && low > high + 10); assert.ok(Math.abs(numbers(drawn('crowd', 'mid'))[1] - y(crowd.usual.mid)) < .06); }
{ const place = (e) => [parseFloat(e.style.left), parseFloat(e.style.top)], dot = place(b.$('pic-mood').children.at(-1)), log = (x) => Math.log(x) / Math.log(3) * 50; assert.ok(Math.abs(dot[0] - 50 - log(mood.trading)) < .02 && Math.abs(dot[1] - 50 + log(mood.moves)) < .02, 'the dot is at ' + dot);
  const corner = Object.fromEntries(b.$('pic-mood').all().filter((p) => p.className.startsWith('corner')).map((p) => [p.textContent, place(p)])); assert.deepEqual(corner, { 'Calm and quiet': [0, 50], 'Calm and busy': [50, 50], 'Wild and quiet': [0, 0], 'Wild and busy': [50, 0] }); }
{ /* The wall is made up from 0.2% to 0.3% above the price: more than any other step, and from +0.5% at 0 down to the price at 500 */ const [, y, long, to] = numbers(drawn('jump', 'largest')), others = [...drawn('jump', 'waits').matchAll(/H([\d.]+)V/g)].map((x) => Number(x[1])); assert.ok(y > 200 && to < 300 && others.length === 19 && others.every((x) => x <= long), y + ' ' + to); }
assert.ok(b.$('jump').textContent.includes('Binance reports at most one forced close per second and coin, so a crash looks smaller than it was. Waiting orders can be taken back at any time.'));
/* Forced closes: a sell closed a long */
say_('market', { e: 'forceOrder', o: { T: now, p: '100000', ap: '100000', z: '2', S: 'SELL' } }); say_('market', { e: 'forceOrder', o: { T: now, p: '100000', ap: '100000', z: '0.5', S: 'BUY' } }); await alive(5000); assert.ok(b.said('closes').endsWith(': 1 long for $200K and 1 short for $50K.'), b.said('closes')); assert.ok(b.said('closes').startsWith('Forced closes seen since ' + clock(NOON) + ': '));
/* In a crash the feed keeps only the newest ones, and the page then says since when */
{ const close = (n) => { for (let i = 0; i < n; i += 1) say_('market', { e: 'forceOrder', o: { T: now, p: '100000', ap: '100000', z: '1', S: 'SELL' } }); }; close(998); await alive(120e3); const second = now; close(1001); await alive(5000); assert.equal(b.said('closes'), 'Forced closes seen since ' + clock(second) + ': 1,001 longs for $100M and 0 shorts.'); }

/* ---------- one hour in every picture ---------- */
const slide = (at) => { b.$('hour').value = String(at); b.$('hour').oninput(); }, read = () => ['trend', 'mood', 'crowd', 'push'].map((k) => b.said('read-' + k)), crosses = () => ['trend', 'crowd', 'push'].map((k) => b.$('cross-' + k).hidden ? null : b.$('cross-' + k).style.left);
const day = clock(hour - 672 * H) + ': '; slide(0); assert.ok(read().every((text) => text.startsWith(day))); assert.deepEqual([read()[0], read()[3], crosses()], [day + 'the price was 0.0% against the start of these 28 days.', day + 'not in these 24 hours.', ['0.00%', '0.00%', null]]); assert.equal(read()[1] === day + 'not known.', mood.line[0] === null); assert.equal(b.said('when'), clock(hour - 672 * H)); assert.equal(b.$('hour').kept['aria-valuetext'], b.said('when'));
slide(672 - 336); assert.ok(read()[0].includes((Math.abs(trend.line[336]) * 100).toFixed(1) + '%') && read()[2].includes((Math.abs(crowd.line[336]) * 100).toFixed(4) + '% every 8 hours')); assert.equal(b.said('say-trend'), trend.say); // the sentence stays about now
const over = (k, x) => b.$('over-' + k).onpointermove({ clientX: x * 1000 }); over('push', 1); assert.ok(read()[0].startsWith(clock(hour)) && read()[3].startsWith(clock(hour))); over('push', 0); assert.ok(read().every((text) => text.startsWith(clock(hour - 23 * H))), read()[3]); assert.ok(crosses().every(Boolean)); assert.ok(!b.$('pic-mood').querySelector('.picked').hidden); b.$('over-push').onpointerleave();
assert.ok(read()[0].startsWith(clock(hour - 336 * H))); over('trend', 1); assert.equal(crosses()[1], '100.00%'); b.$('over-trend').onpointerleave(); slide(672);

/* ---------- a new hour ---------- */
{ const count = () => [of('hours').length, of('paid').length]; assert.deepEqual(count(), [1, 1]); await alive(hour + H + 15e3 - now); assert.deepEqual(count(), [1, 1], 'too early'); await alive(50e3); assert.deepEqual(count(), [2, 2]); assert.equal(b.said('asof'), 'As of ' + clock(hour + H).slice(-5)); right('BTC', hour + H); await alive(600e3); assert.deepEqual(count(), [2, 2]);
  behind = H; await alive(hour + 2 * H + 50e3 - now); assert.equal(b.said('asof'), 'As of ' + clock(hour + H).slice(-5)); behind = 0; await alive(95e3); right('BTC', hour + 2 * H); } // Binance was late with it

/* ---------- without a live connection no old number stays ---------- */
{ const parts = ['push', 'jump'].flatMap((k) => ['say-', 'more-', 'read-'].map((p) => p + k)).concat('closes'); assert.ok(parts.every((id) => b.said(id))); await pass(12e3); assert.equal(b.said('status'), 'No live data');
  for (const k of ['push', 'jump']) { assert.equal(b.said('say-' + k), 'There is no live data: Binance can’t be reached. The page tries again by itself.'); assert.ok(b.$('say-' + k).className.includes('bad')); assert.deepEqual([b.said('more-' + k), b.said('read-' + k), b.$('use-' + k).disabled], ['', '', true]); } for (const id of ['pic-push', 'pic-sum', 'pic-jump', 'ends-push', 'ends-jump', 'closes']) assert.equal(b.$(id).textContent + b.$(id).children.length, '0', id);
  assert.ok(b.$('cross-push').hidden); assert.ok(b.said('say-trend') && !b.$('say-trend').className.includes('no')); }

/* ---------- one source is down ---------- */
for (const [source, blank] of [['hours', ['trend', 'mood']], ['paid', ['crowd']]]) {
  down.clear(); down.add(source); await open(NOON); const good = weeks.filter((k) => !blank.includes(k)), before = of(source).length;
  for (const k of blank) { assert.ok(/^Binance didn’t send the (prices|payments) .* again in a minute\.$/.test(b.said('say-' + k)), b.said('say-' + k)); assert.ok(b.$('say-' + k).className.includes('bad')); assert.equal(b.$('pic-' + k).children.length, 0); assert.ok(b.$('use-' + k).disabled); }
  for (const k of good) assert.ok(!b.$('say-' + k).className.includes('no') && !b.$('use-' + k).disabled, k); await pass(59e3); assert.equal(of(source).length, before); down.clear(); await pass(31e3); assert.equal(of(source).length, before + 1); assert.equal(of(source === 'paid' ? 'hours' : 'paid').length, 1); right('BTC');
}
/* Hours that are too old, and a PC that slept */
behind = H; await open(NOON); assert.ok(b.said('say-trend').startsWith('The newest full hour the page has ended ' + clock(hour - H)) && b.$('say-mood').className.includes('bad')); assert.ok(!b.$('say-crowd').className.includes('no')); behind = 0;
await open(NOON); right('BTC'); held = []; now += 5 * H; b.heard.visibilitychange(); assert.ok(weeks.every((k) => b.$('say-' + k).className.includes('bad'))); held.forEach((r) => r()); held = null; await rest(); right('BTC', hour + 5 * H);

/* The clock of this PC is two hours ahead, and nobody knows it before the first message */
ahead = 2 * H; await open(NOON + ahead); held = []; await connect(); assert.ok(b.$('say-crowd').className.endsWith(' no wait'), 'an answer about an hour that is still to come'); assert.equal(b.said('asof'), 'As of ' + clock(hour).slice(-5)); held.forEach((r) => r()); held = null; await rest(); right('BTC'); assert.equal(b.said('asof'), 'As of ' + clock(hour).slice(-5)); assert.deepEqual([of('hours').length, of('paid').length], [2, 2]); await alive(60e3); assert.deepEqual([of('hours').length, of('paid').length], [2, 2]);
held = []; await open(NOON + ahead); await connect(); { const [first, second] = [held.slice(0, -2), held.slice(-2)]; assert.equal(of('paid').length, 2); second.forEach((r) => r()); await rest(); right('BTC'); first.forEach((r) => r()); held = null; await rest(); right('BTC'); } ahead = 0; // the answer to the wrong question comes last

/* ---------- another coin ---------- */
held = []; await open(NOON); const old = [...b.sockets]; press('SOL'); assert.ok(old.length && old.every((s) => s.closed), 'the feed of the other coin goes on'); const [first, second] = [held.slice(0, -2), held.slice(-2)]; second.forEach((r) => r()); await rest(); const sol = said(); right('SOL'); first.forEach((r) => r()); held = null; await rest(); assert.deepEqual(said(), sol, 'a late answer about BTC stands under SOL');
assert.equal(b.saved.get('valain-coin'), 'SOL'); slide(300); press('BTC'); assert.ok(b.$('say-trend').className.endsWith(' no wait')); await rest(); right('BTC'); assert.equal(b.said('when'), clock(hour - 372 * H), 'another coin loses the chosen hour'); slide(672); press('SOL'); await rest(); right('SOL'); assert.deepEqual(b.$('coins').children.map((x) => x.kept['aria-pressed']), ['false', 'false', 'true', 'false']); assert.ok(b.said('say-crowd').startsWith('Shorts pay longs ')); assert.notEqual(m.trend(bars('SOL')).say, m.trend(bars('BTC')).say);
for (const coin of ['ETH', 'WIF']) { press(coin); await rest(); await connect(); right(coin); assert.deepEqual(usable(), [false, false, false, false, false]); for (const k of weeks) assert.ok(b.said('off-' + k).startsWith('Not on ' + coin + '. '), b.said('off-' + k)); assert.ok(b.said('off-push') && b.said('off-jump')); }
/* No difference, no rule */
flat = true; await open(NOON, 'briefing.html', (x) => x.saved.set('valain-coin', 'SOL')); assert.deepEqual([b.said('say-trend'), usable(), b.said('off-trend')], ['At the same price as 28 days ago.', [false, false, false, false, false], 'Nothing is different here, so there is no rule to try.']); assert.ok(b.said('say-mood').startsWith('Nothing was traded or nothing moved')); flat = false;
/* A name that is no coin */
await open(NOON, 'briefing.html', (x) => x.saved.set('valain-coin', 'toString')); right('BTC');

/* ---------- from the button to the form ---------- */
await open(NOON, 'briefing.html', (x) => x.saved.set('valain-coin', 'SOL')); [trend, mood, crowd] = right('SOL'); const texts = {};
for (const [k, a] of [['trend', trend], ['mood', mood], ['crowd', crowd]]) { location.href = ''; b.$('use-' + k).onclick(); texts[k] = b.session.get('valain-from'); assert.equal(location.href, '/live'); assert.deepEqual(JSON.parse(texts[k]), { coin: 'SOL', saw: '2027-02-20 14:00 UTC, ' + a.saw('SOL'), data: a.data }); assert.ok(a.saw('SOL').includes(a.rule) && badge('SOL', a.data).state === 'today'); }
const boxes = () => b.page.querySelectorAll('#data input').filter((e) => e.checked).map((e) => e.value), form = () => ['saw', 'who', 'then', 'wrong', 'not', 'boring'].map((id) => b.$(id).value);
const shut = '{"idea":true}', arrive = (text) => open(NOON, 'live.html', (x) => { x.saved.set('valain-shut', shut); x.saved.set('valain-coin', 'BTC'); if (text !== null) x.session.set('valain-from', text); });
for (const [k, a] of [['trend', trend], ['mood', mood], ['crowd', crowd]]) { await arrive(texts[k]); assert.deepEqual([form(), boxes(), coin(), b.seen('p-idea'), document.activeElement === b.$('who'), b.session.size], [['2027-02-20 14:00 UTC, ' + a.saw('SOL'), '', '', '', '', ''], a.data, 'SOL', true, true, 0]); assert.ok(b.said('can').startsWith('Can be tested today')); assert.ok(b.$('save').disabled); }
/* Anything else that stands there does nothing, and is gone afterwards */
const good = JSON.parse(texts.trend), change = (more) => JSON.stringify({ ...good, ...more });
for (const text of [null, '', '{', 'null', '5', '[]', '{}', '"SOL"', change({ coin: 'DOGE' }), change({ coin: 'toString' }), change({ coin: ['SOL'] }), change({ coin: undefined }), change({ saw: 5 }), change({ saw: ['x'] }), change({ saw: undefined }), change({ data: 'candles' }), change({ data: ['candles', 'moon'] }), change({ data: [['candles']] }), change({ data: ['toString'] }), change({ data: null })]) { await arrive(text); assert.deepEqual([form(), boxes(), coin(), b.seen('p-idea'), document.activeElement, b.session.size], [['', '', '', '', '', ''], [], 'BTC', false, null, 0], String(text)); }
/* Text goes in as text */
await arrive(change({ saw: '<b>x</b>' })); assert.equal(b.$('saw').value, '<b>x</b>');
console.log('OK');
