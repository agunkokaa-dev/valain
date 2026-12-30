/* P10.30, P10.31: gives briefing.mjs the cases of test_briefing.py, which are answers as Binance sends them, and prints what it makes of them. What is right is worked out there: nothing is expected here. */
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [folder, file] = process.argv.slice(2), there = join(dirname(file), 'static');
mkdirSync(there);   /* a copy with addresses that node can load */
for (const name of readdirSync(folder)) if (name.endsWith('.mjs')) writeFileSync(join(there, name), readFileSync(join(folder, name), 'utf8').replace(/(['"])\/static\//g, '$1./'));
const load = (name) => import(pathToFileURL(join(there, name)));
const briefing = await load('briefing.mjs'), { LiveFeed, Market } = await load('feed.mjs'), { near } = await load('scale.mjs');

/* A case that throws is an answer too, so that it doesn't hide the others. */
const attempt = (does) => { try { return does(); } catch (e) { return { threw: String(e) }; } };
const out = [];
for (const { coin, now, c, klines, funding, five, book, changes, lost } of JSON.parse(readFileSync(file, 'utf8'))) {
  /* The candles and the order book go through the live feed itself, only without a connection. */
  const m = new Market(coin), feed = Object.assign(Object.create(LiveFeed.prototype), { m, changes: [], ready() {}, get: async () => five });
  if (five.length) await feed.bars(coin + 'USDT');
  if (book) { feed.answer = book; feed.changes = [{ U: 1, u: book.lastUpdateId, b: [], a: [] }]; feed.join(); for (const d of changes) feed.apply(d); }
  if (lost) m.bookOk = false;
  const bars = briefing.hours(klines), events = briefing.rates(funding);
  const answers = { trend: () => briefing.trend(bars, now), mood: () => briefing.mood(bars, now), crowd: () => briefing.crowd(events, c), push: () => briefing.push(m.m5, now), jump: () => briefing.jump(m) };
  out.push({ hours: bars, rates: events, end: bars.length ? briefing.end(bars) : null, from: briefing.from(now), paidFrom: briefing.paidFrom(now), opens: briefing.opens(now), near: near(m),
    ...Object.fromEntries(Object.entries(answers).map(([name, does]) => [name, attempt(() => { const a = does(); return a.saw ? { ...a, saw: a.saw(coin) } : a; })])) });
}
/* JSON would write NaN as null, and null has a meaning here. */
process.stdout.write(JSON.stringify(out, (_, v) => typeof v === 'number' && !Number.isFinite(v) ? String(v) : v));
