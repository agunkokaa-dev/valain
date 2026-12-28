/* What the Backtest page works out from the days and the trades of a run (P10.18). Nothing here touches a page, so node can test it.
   A day is a whole number: the days since 1970, in UTC. Places in a picture go from 0 at the left or the top to 1. */
import { random, ticks } from './runs.mjs';

const MS = 864e5;
export const number = (day) => Date.parse(day + 'T00:00:00Z') / MS;
export const date = (n) => new Date(n * MS).toISOString().slice(0, 10);

/* The account at the end of each tested day. sums: USDT won or lost since the first day. falls: how far it is below its highest balance so far, as a share of that, as fall_shares() in honest.py. last: the last day of the plan, also if the run isn't there yet. Null if no day is tested. */
export function account(run, wallet) {
  const tests = run.windows.map((w) => w.test).filter(Boolean); if (!tests.length) return null;
  const days = run.done.flatMap((w) => w.days), first = number(tests[0][0]); let sum = 0, top = wallet;
  const sums = days.map((v) => { sum += v; return sum; }), falls = sums.map((v) => { top = Math.max(top, wallet + v); return (top - wallet - v) / top; });
  return { first, last: number(tests.at(-1)[1]), days, sums, falls };
}
/* The day on which a trade counts: an order at midnight sharp belongs to the new day, except at the very end of its test, as in equity.py */
export function placed(trades, run) {
  const ends = run.windows.filter((w) => w.test).map((w) => w.test.map(number));
  return trades.map((t, i) => { const opened = Date.parse(t.opened) / MS, closed = Date.parse(t.closed) / MS, end = ends.find(([a, b]) => opened >= a && opened < b + 1)?.[1] ?? Infinity; return { ...t, i, closing: closed, day: Math.min(Math.floor(closed), end) }; });
}
/* What the price did for a trade, before any cost */
export const move = (t) => (t.side === 'short' ? -1 : 1) * t.amount * (t.close_price - t.open_price);
const add = (list) => list.reduce((a, v) => a + v, 0);

/* The numbers of some days, both included. Null: not known. trades: of these days, or null if nobody knows them */
export function totals(a, trades, [from, to]) {
  const i = from - a.first, j = Math.min(to - a.first, a.days.length - 1), known = j >= i, fall = known && a.falls ? Math.max(0, ...a.falls.slice(i, j + 1)) : null;
  return { profit: known ? a.sums[j] - (i ? a.sums[i - 1] : 0) : null, fall, trades: trades && trades.length, won: trades && trades.filter((t) => t.profit > 0).length, costs: trades && add(trades.map((t) => t.profit - move(t))) };
}
export const within = (trades, days) => days ? trades.filter((t) => t.day >= days[0] && t.day <= days[1]) : trades;

/* ---------- places ---------- */
/* Round numbers that hold all of these and 0, and the place of a value between them */
export function scale(values) {
  let low = 0, high = 0; for (const v of values) { low = Math.min(low, v); high = Math.max(high, v); }
  const marks = ticks(low, high), top = marks.at(-1), all = top - marks[0];
  return { marks, y: (v) => (top - v) / all };
}
const p = (v) => (v * 1000).toFixed(1);
/* A line through [x, value], in two parts: at 0 and above it, and below it, cut where it crosses. area: the same down to 0. */
export function cut(points, y) {
  const out = { plus: '', minus: '', area: '' }, last = {}, zero = p(y(0));
  const go = (side, x0, v0, x1, v1) => { if (last[side] !== x0) out[side] += 'M' + p(x0) + ' ' + p(y(v0)); out[side] += 'L' + p(x1) + ' ' + p(y(v1)); last[side] = x1; };
  points.forEach(([x1, v1], i) => {
    if (!i) return; const [x0, v0] = points[i - 1];
    if (v0 * v1 < 0) { const x = x0 + (x1 - x0) * v0 / (v0 - v1); go(v0 > 0 ? 'plus' : 'minus', x0, v0, x, 0); go(v1 > 0 ? 'plus' : 'minus', x, 0, x1, v1); } else go(v0 + v1 >= 0 ? 'plus' : 'minus', x0, v0, x1, v1);
  });
  if (points.length > 1) out.area = 'M' + p(points[0][0]) + ' ' + zero + points.map(([x, v]) => 'L' + p(x) + ' ' + p(y(Math.max(0, v)))).join('') + 'L' + p(points.at(-1)[0]) + ' ' + zero + 'Z';
  return out;
}
/* The picture: where a day begins (x), its three lanes, and each trade as a spot. limit: a share. If only some trades are chosen, the line goes in steps and has no falls. */
export function lanes(a, trades, limit) {
  const wide = a.last + 1 - a.first, x = (day) => (day - a.first) / wide, end = (i) => (i + 1) / wide;
  const money = scale(a.sums), shares = a.falls ?? [], deep = scale([100 * limit * 1.2, ...shares.map((v) => 100 * v)]), most = deep.marks.at(-1);
  const line = cut([[0, 0], ...a.sums.flatMap((v, i) => a.falls ? [[end(i), v]] : [[end(i), a.sums[i - 1] ?? 0], [end(i), v]])], money.y), under = (v) => 100 * v / most;
  const falls = shares.length ? 'M0 0' + shares.map((v, i) => 'L' + p(end(i)) + ' ' + p(under(v))).join('') : '', fallen = falls && falls + 'L' + p(end(shares.length - 1)) + ' 0Z';
  const each = scale((trades ?? []).map((t) => t.profit)), spots = (trades ?? []).map((t) => ({ t, x: Math.min(1, x(t.closing)), y: each.y(t.profit) }));
  const drawn = (won) => { const mine = spots.filter((s) => s.t.profit > 0 === won), zero = p(each.y(0)); return [mine.map((s) => 'M' + p(s.x) + ' ' + zero + 'V' + p(s.y)).join(''), mine.map((s) => 'M' + p(s.x) + ' ' + p(s.y) + 'h.01').join('')]; };
  return { x, day: (at) => Math.max(a.first, Math.min(a.last, a.first + Math.floor(at * wide))), money, line, falls, fallen, under, deep: deep.marks, each, spots, won: drawn(true), lost: drawn(false) };
}
/* The trade whose spot is nearest to a place, given in pixels, or null if none is near */
export function nearest(spots, px, py, wide, high, reach = 30) {
  let best = null, far = reach; for (const s of spots) { const d = Math.hypot(s.x * wide - px, s.y * high - py); if (d <= far) { far = d; best = s.t; } }
  return best;
}
/* The years and test windows that can be chosen, each as [name, from, to] */
export function periods(a) {
  const years = []; for (let y = Number(date(a.first).slice(0, 4)); y <= Number(date(a.last).slice(0, 4)); y += 1) years.push([String(y), Math.max(a.first, number(y + '-01-01')), Math.min(a.last, number(y + '-12-31'))]);
  return years;
}

/* ---------- the candles beside a trade ---------- */
/* Candles as the app sends them, [opened, open, high, low, close, length] in minutes. If there are more than fit, several make a larger one. */
export function joined(list, most = 70) {
  if (list.length < 2) return list;
  const all = list.at(-1)[0] + list.at(-1)[5] - list[0][0], step = Math.min(...list.map((c) => c[5])), size = [1, 2, 3, 4, 6, 8, 12, 24, 48, 72, 168, 336, 720].map((k) => k * step).find((s) => all / s <= most) ?? Math.ceil(all / most / step) * step, out = [];
  for (const [t, o, h, l, c, own] of list) {
    const length = Math.max(size, own), at = Math.floor(t / length) * length, last = out.at(-1);
    if (last && last[0] === at && last[5] === length) { last[2] = Math.max(last[2], h); last[3] = Math.min(last[3], l); last[4] = c; } else out.push([at, o, h, l, c, length]);
  }
  return out;
}
/* Where they are drawn, with the entry, the exit and the stop. A stop far away would press the candles flat, so it is only named then. */
export function around(list, t) {
  const start = list[0][0], end = list.at(-1)[0] + list.at(-1)[5], minute = (s) => Date.parse(s) / 6e4, x = (m) => Math.max(0, Math.min(1, (m - start) / (end - start)));
  let low = Math.min(t.open_price, t.close_price), high = Math.max(t.open_price, t.close_price); for (const c of list) { low = Math.min(low, c[3]); high = Math.max(high, c[2]); }
  const room = high - low, far = t.stop < low - room / 2 ? 'below' : t.stop > high + room / 2 ? 'above' : ''; if (!far) { low = Math.min(low, t.stop); high = Math.max(high, t.stop); }
  const edge = (high - low || 1) * .05, y = (v) => (high + edge - v) / (high - low + 2 * edge);
  const drawn = (up) => { const mine = list.filter((c) => c[4] >= c[1] === up); return [mine.map(([at, , h, l, , size]) => 'M' + p(x(at + size / 2)) + ' ' + p(y(h)) + 'V' + p(y(l))).join(''), mine.map(([at, o, , , c, size]) => { const top = Math.min(y(o), y(c)), tall = Math.max(.004, Math.abs(y(o) - y(c))); return 'M' + p(x(at + size * .15)) + ' ' + p(top) + 'H' + p(x(at + size * .85)) + 'V' + p(top + tall) + 'H' + p(x(at + size * .15)) + 'Z'; }).join('')]; };
  return { up: drawn(true), down: drawn(false), entry: [x(minute(t.opened)), y(t.open_price)], exit: [x(minute(t.closed)), y(t.close_price)], stop: far ? null : y(t.stop), far };
}

/* Several accounts over each other, on one time axis and one scale: each a line from 0 on its first day, and where it ends */
export function together(list) {
  const first = Math.min(...list.map((a) => a.first)), last = Math.max(...list.map((a) => a.first + a.days.length)), x = (day) => (day - first) / (last - first || 1), { marks, y } = scale(list.flatMap((a) => a.sums));
  return { first, last: last - 1, x, y, marks, lines: list.map((a) => 'M' + p(x(a.first)) + ' ' + p(y(0)) + a.sums.map((v, i) => 'L' + p(x(a.first + i + 1)) + ' ' + p(y(v))).join('')), ends: list.map((a) => [x(a.first + a.days.length), y(a.sums.at(-1) ?? 0)]) };
}

/* ---------- where the result came from (P10.19) ---------- */
const HELD = [['Up to 4 hours', 4], ['4 to 24 hours', 24], ['1 to 7 days', 168], ['More than 7 days', Infinity]], hours = (t) => (Date.parse(t.closed) - Date.parse(t.opened)) / 36e5;
export const PARTS = { Coin: (t) => t.pair.replace(/USDT$/, ''), Side: (t) => t.side, 'How it ended': (t) => t.exit, 'How long it was held': (t) => HELD.find(([, most]) => hours(t) <= most)[0] };
/* The trades by one of these: [name, their result, how many, how many won]. Largest result first, but the times in their own order. Each trade is in one row, so the rows add up. */
export function parts(trades, by) {
  const rows = new Map(); for (const t of trades) { const name = PARTS[by](t), r = rows.get(name) ?? [name, 0, 0, 0]; r[1] += t.profit; r[2] += 1; r[3] += t.profit > 0; rows.set(name, r); }
  return by === 'How long it was held' ? HELD.filter(([name]) => rows.has(name)).map(([name]) => rows.get(name)) : [...rows.values()].sort((a, b) => b[1] - a[1]);
}
/* What is left without the best trades: at 0 all of them, then without the best one, two, … up to `most`, or fewer if there are fewer trades */
export function lucky(trades, most = 10) {
  let left = add(trades.map((t) => t.profit)); return [left, ...trades.map((t) => t.profit).sort((a, b) => b - a).slice(0, most).map((v) => { left -= v; return left; })];
}
/* What the price did and what each cost took, [name, USDT]. They add up to the result. The parts of the costs are only known for a verdict. */
export function paid(trades) {
  const of = (f) => add(trades.map(f)), known = trades.length && trades.every((t) => t.costs), fell = known ? of((t) => t.costs.liquidation) : 0;
  return [['Price move', of(known ? (t) => t.costs.before : move)], ...(known ? [['Fees', -of((t) => t.costs.fees)], ['Funding', of((t) => t.costs.funding)], ['Market impact', -of((t) => t.costs.impact)], ...(fell ? [['Liquidation', fell]] : [])] : [['All costs', of((t) => t.profit - move(t))]])];
}
/* The account if there had been only these trades. What it was worth while a trade was open isn't known, so it moves when one closes, and how far it fell isn't known. */
export function only(a, trades) {
  const days = a.days.map(() => 0); for (const t of trades) days[t.day - a.first] += t.profit; let sum = 0;
  return { ...a, days, sums: days.map((v) => { sum += v; return sum; }), falls: null };
}
/* An account that starts with the full wallet on the first tested day, and one on each first of a month: after how many days it had fallen by the limit, or null. The rule of survival() in honest.py: only starts with `watched` days left, and exactly at the limit counts. */
export function months(a, wallet, limit, watched) {
  const found = [];
  for (let i = 0; i + watched <= a.days.length; i += 1) {
    const day = date(a.first + i); if (i && !day.endsWith('-01')) continue;
    let now = wallet, top = wallet, hit = limit <= 1e-9 ? 0 : null; for (let d = 1; d <= watched && hit === null; d += 1) { now += a.days[i + d - 1]; top = Math.max(top, now); if ((top - now) / top >= limit - 1e-9) hit = d; }
    found.push({ day, hit });
  }
  return found;
}

/* ---------- which run ---------- */
/* Every run in one group, in the order of time inside it: this is no ranking */
export function groups(list) {
  const of = (r) => r.error ? 'Can’t be read' : r.state === 'running' ? 'Going on now' : r.exam ? 'Exams' : r.kind === 'verdict' ? 'Verdicts' : r.kind === 'hyperopt' ? 'Searches for values' : random(r) ? 'Random rules (P7.12)' : 'Backtests';
  return ['Going on now', 'Verdicts', 'Searches for values', 'Backtests', 'Random rules (P7.12)', 'Exams', 'Can’t be read'].map((name) => [name, list.filter((r) => of(r) === name)]).filter(([, runs]) => runs.length);
}
