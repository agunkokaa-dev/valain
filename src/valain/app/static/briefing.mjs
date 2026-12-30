/* The five answers of the Market briefing (P10.30, P10.31, P10.34): arithmetic and words, as docs/spec/briefing.md says. Nothing here touches the page, so node can test it. */
import { money } from '/static/scale.mjs';

export const H = 3600e3, FRESH = Date.UTC(2027, 0, 1), WINDOW = 672;   /* no hour from before FRESH (D-036); market.py refuses them too */
const DAY = 24, M5 = 300e3, SAME = 1e-12, STEPS = [0.001, 0.0005, 0.0002, 0.0001];

/* How far back it asks: enough for the state of the market 28 days ago, which looks at the 28 days before it */
const back = (now, n) => Math.max(FRESH, Math.floor(now / H) * H - n * H);
export const from = (now) => back(now, 1400), paidFrom = (now) => back(now, 721);
export const hours = (klines) => klines.slice(0, -1).map((k) => ({ t: k[0], c: +k[4], v: +k[5] }));   /* the last one is still running */
export const rates = (rows) => rows.map((r) => ({ t: Math.round(r.fundingTime / H) * H, r: +r.fundingRate }));   /* Binance is some milliseconds late */
export const end = (bars) => bars.at(-1).t + H;

const mean = (a) => a.reduce((s, x) => s + x, 0) / a.length;
const part = (sorted, q) => { const at = (sorted.length - 1) * q, i = Math.floor(at); return sorted[i] + (sorted[Math.min(i + 1, sorted.length - 1)] - sorted[i]) * (at - i); };
const order = (a) => [...a].sort((x, y) => x - y), median = (a) => part(order(a), 0.5);
const places = (f) => Array.from({ length: WINDOW + 1 }, (_, i) => f(i));   /* the hours from 28 days ago to now */
const price = (v) => v.toLocaleString('en-US', { maximumFractionDigits: 10 });
export const signed = (v, digits = 2) => { const s = (Math.abs(v) * 100).toFixed(digits); return (Number(s) ? v < 0 ? '−' : '+' : '') + s + '%'; };
export const times = (x) => (x < 1 ? Math.min(x, 0.99) : x).toFixed(2);   /* what is below normal never shows as 1.00 */
const paid = (r) => { const s = (Math.abs(r) * 100).toFixed(4); return (r < 0 && s !== '0.0000' ? '−' : '') + s + '%'; };
export const least = (r) => { const s = paid(Math.abs(r)); return s === '0.0000%' ? 'less than 0.0001%' : s; };
const saw = (what, rule) => (coin) => coin + what + (rule ? ' As a rule on 1-hour candles: ' + rule : '');

export const EARLY = 'Not before 29 January 2027: it needs 28 days, and the days before 2027 are held back.';
/* How many of the first 28 days are over, and how many days are left until questions 1 to 3 have answers */
export const opens = (now) => ({ over: Math.min(28, Math.max(0, Math.floor((now - FRESH) / DAY / H))), left: Math.max(0, Math.ceil((FRESH + (WINDOW + 1) * H - now) / DAY / H)) });
/* Why there are not 28 days of hours, or nothing */
function lacks(bars, now) {
  const until = bars.length ? end(bars) : now;
  if (until < FRESH + (WINDOW + 1) * H) return EARLY;
  if (bars.length <= WINDOW) return 'Binance has fewer than 28 days of this coin.';
  return bars.at(-1).t - bars.at(-1 - WINDOW).t === WINDOW * H ? '' : 'An hour is missing in what Binance sent, so this can’t be worked out.';
}

/* 1. Which way over the last weeks? */
export function trend(bars, now = Date.now()) {
  const none = lacks(bars, now); if (none) return { none };
  const last = bars.slice(-1 - WINDOW), mark = last[0].c, line = last.map((b) => b.c / mark - 1), change = line[WINDOW], p = Math.abs(change) * 100, by = p < 0.05 ? 'less than 0.1%' : p.toFixed(1) + '%';
  const rule = change ? 'close ' + (change > 0 ? '>' : '<') + ' ago(close, 672)' : null, way = change > 0 ? 'higher' : 'lower';
  return { change, mark, line, rule, data: ['candles'], short: change ? (change > 0 ? 'Higher' : 'Lower') + ' by ' + by : 'The same price', say: !change ? 'At the same price as 28 days ago.' : (change > 0 ? 'Higher' : 'Lower') + ' than 28 days ago, by ' + by + '.',
    more: '28 days ago it was ' + price(mark) + ', and at the last full hour ' + price(last[WINDOW].c) + '.', saw: saw(change ? ' is ' + by + ' ' + way + ' than 28 days ago.' : ' is at the same price as 28 days ago.', rule) };
}

/* 2. Calm or wild? Quiet or busy? */
const MEANS = {
  'Calm and quiet': 'Smaller moves and less trading than normal.',
  'Calm and busy': 'More is traded than normal, but the price moves less.',
  'Wild and quiet': 'Bigger moves than normal with less trading. An order may get a worse price.',
  'Wild and busy': 'Bigger moves and more trading than normal. A stop is reached sooner.',
};
export const STATES = Object.keys(MEANS), named = ({ moves, trading }) => (moves < 1 ? 'Calm' : 'Wild') + ' and ' + (trading < 1 ? 'quiet' : 'busy');
export function mood(bars, now = Date.now()) {
  const none = lacks(bars, now); if (none) return { none };
  const moved = bars.map((b, i) => i ? Math.abs(b.c / bars[i - 1].c - 1) : 0), volume = bars.map((b) => b.v);
  const line = places((i) => {
    const to = bars.length - WINDOW + i, first = to - WINDOW; if (first < 1 || bars[to - 1].t - bars[first - 1].t !== WINDOW * H) return null;
    const against = (a) => mean(a.slice(to - DAY, to)) / mean(a.slice(first, to)), found = { moves: against(moved), trading: against(volume) }; return found.moves >= 0 && found.trading >= 0 ? found : null;   /* not a number if nothing moved, or nothing was traded */
  }), last = line[WINDOW]; if (!last) return { none: 'Nothing was traded or nothing moved in these 28 days.' };
  const name = named(last), move = 'sma(abs(close / ago(close, 1) - 1), ', words = 'in the last 24 hours the price moved ' + times(last.moves) + ' times and the trading was ' + times(last.trading) + ' times as much as normal.';
  const rule = move + '24) ' + (last.moves < 1 ? '<' : '>=') + ' ' + move + '672) and sma(volume, 24) ' + (last.trading < 1 ? '<' : '>=') + ' sma(volume, 672)';
  return { ...last, name, short: name, text: MEANS[name], line, rule, data: ['candles', 'volume'], say: name + '.', more: 'I' + words.slice(1), saw: saw(' was ' + name.toLowerCase() + ': ' + words, rule) };
}

/* 3. Is one side too crowded? events: from rates(). c: the hour that the other answers are about */
export function crowd(events, c) {
  if (c < FRESH + WINDOW * H) return { none: EARLY };
  const known = events.filter((e) => e.t < c), first = known.findLastIndex((e) => e.t < c - (WINDOW - 1) * H); if (first < 0) return { none: 'Binance has fewer than 28 days of payments for this coin.' };
  const every = known.length - first > 1 ? known[first + 1].t - known[first].t : 0; if (!every || known.some((e, i) => i > first && e.t - known[i - 1].t !== every) || c - known.at(-1).t > every) return { none: 'The time between payments changed in these 28 days, or one is missing, so the rates can’t be compared.' };
  /* held[k]: the rate that a rule sees at the candle that closes k hours before c */
  const held = Array.from({ length: WINDOW + DAY }, (_, k) => known.findLast((e) => e.t < c - k * H)?.r), over = (k, n) => { const seen = held.slice(k, k + n); return seen.length < n || seen.includes(undefined) ? null : mean(seen); };
  const line = places((i) => over(WINDOW - i, DAY)), rate = line[WINDOW], normal = over(0, WINDOW), days = Array.from({ length: 27 }, (_, k) => over((k + 1) * DAY, DAY)), way = Math.sign(rate);
  const same = days.filter((d) => Math.abs(d - rate) <= SAME).length, less = days.filter((d) => way * (rate - d) > SAME).length, sorted = order(line.filter((x) => x !== null)), [low, mid, high] = [0.25, 0.5, 0.75].map((q) => part(sorted, q));
  const nobody = Math.abs(rate) <= SAME, pays = nobody ? 'neither side pays the other' : (rate > 0 ? 'longs pay shorts ' : 'shorts pay longs ') + least(rate) + ' every ' + every / H + (every > H ? ' hours' : ' hour'), days27 = nobody ? '' : ', more than on ' + less + ' of the 27 days before' + (same ? ' and the same as on ' + same : '');
  const rule = Math.abs(rate - normal) <= SAME ? null : 'sma(funding_rate, 24) ' + (rate > normal ? '>' : '<') + ' sma(funding_rate, 672)', words = pays + days27 + '.', against = ' The rate is ' + (!rule ? 'the same as' : rate > normal ? 'above' : 'below') + ' its average of 28 days, ' + paid(normal) + '.' + (Math.min(rate, normal, low) < 0 ? ' Below 0 shorts pay longs.' : '');
  return { rate, every: every / H, less, same, usual: { low, mid, high }, line, rule, data: ['funding'], short: nobody ? 'Neither side' : rate > 0 ? 'Longs pay' : 'Shorts pay', say: words[0].toUpperCase() + words.slice(1), more: against.slice(1), saw: saw(': ' + words + against, rule) };
}

/* 4. Who is pushing now? m5: the 5-minute candles of the live feed, now: its clock */
export function push(m5, now) {
  const last = m5.filter((b) => b.t + M5 <= now).slice(-288); if (last.length < 288 || last[287].t - last[0].t !== 287 * M5 || now - last[287].t > 3 * M5) return { none: 'It needs the last 24 hours in 5-minute candles without a gap.' };
  const blocks = Array.from({ length: DAY }, (_, i) => { const own = last.slice(i * 12, i * 12 + 12), bought = own.reduce((s, b) => s + b.b, 0), sold = own.reduce((s, b) => s + b.s, 0); return { from: own[0].t, to: own[11].t + M5, bought, sold, net: bought + sold ? (bought - sold) / (bought + sold) : 0, move: own[11].c / own[0].o - 1 }; });
  const { bought, sold, net, move } = blocks[23], usual = (k) => median(blocks.slice(0, 23).map((b) => Math.abs(b[k]))), usualNet = usual('net'), usualMove = usual('move'), side = Math.abs(net) <= usualNet / 2 ? 0 : Math.sign(net), way = Math.abs(move) <= usualMove / 2 ? 0 : Math.sign(move);
  const line = last.map((b) => ({ t: b.t + M5, move: b.c / last[0].o - 1, bought: b.b, sold: b.s }));
  return { net, move, usualNet, usualMove, bought, sold, blocks, line, rule: null, data: ['buyers minus sellers'], short: ['Sellers', 'Neither side', 'Buyers'][side + 1],
    say: (side ? 'More ' + (side > 0 ? 'bought than sold' : 'sold than bought') : 'About as much bought as sold') + ' in the last hour, ' + (way === side ? 'and' : 'but') + ' the price ' + ['fell', 'is flat', 'rose'][way + 1] + '.',
    more: 'Bought ' + money(bought) + ', sold ' + money(sold) + '. The price moved ' + signed(move) + ', in a usual hour ' + (usualMove * 100).toFixed(2) + '%.', saw: saw(': ' + money(bought) + ' bought and ' + money(sold) + ' sold in the last hour.', null) };
}

/* 5. Where could it jump? m: the Market of feed.mjs */
export function jump(m) {
  const little = { none: 'The page knows too little of the order book right now.' }, [bid, ask] = m.best(), mid = (bid + ask) / 2; if (!(bid > 0 && ask < Infinity)) return little;
  const reach = Math.min(m.reach.mid - m.reach.lo, m.reach.hi - m.reach.mid) / m.reach.mid, step = STEPS.find((s) => s * 10 <= reach / 2); if (!step || !m.knows(mid * (1 - 10 * step)) || !m.knows(mid * (1 + 10 * step))) return little;
  const sums = (orders, inside) => { const all = new Array(10).fill(0); for (const [p, q] of orders) for (let k = 0; k < 10; k++) if (inside(p, (k + 1) * step)) { all[k] += p * q; break; } return all; };
  const above = sums(m.asks, (p, far) => p < mid * (1 + far)), below = sums(m.bids, (p, far) => p > mid * (1 - far)), usual = median([...above, ...below]), most = Math.max(...above, ...below), side = above.includes(most) ? 'above' : 'below', k = (side === 'above' ? above : below).indexOf(most), out = most > 0 && most >= 3 * usual ? { side, k } : null;
  const pc = (v) => Number((v * 100).toFixed(2)) + '%';
  return { step, above, below, usual, out, rule: null, data: ['waiting orders', 'forced closes'], short: !out ? 'No place stands out' : (k ? pc(k * step) : 'Right') + ' ' + side, say: out ? 'Many ' + (side === 'above' ? 'sell' : 'buy') + ' orders wait ' + pc(k * step) + ' to ' + pc((k + 1) * step) + ' ' + side + ' the price.' : 'No price stands out within ' + pc(10 * step) + ' above and below.',
    more: 'The largest step holds ' + money(most) + ', a usual one ' + money(usual) + '. A step is ' + pc(step) + ' of the price.', saw: saw(': the largest step of waiting orders holds ' + money(most) + '.', null) };
}
