/* The arithmetic of the live chart (P10.2). Nothing here touches the page, so node can test it. */

export const money = (v) => { const a = Math.abs(v), s = v < 0 ? '−' : ''; return s + '$' + (a >= 1e9 ? (a / 1e9).toFixed(2) + 'B' : a >= 1e6 ? (a / 1e6).toFixed(a >= 1e8 ? 0 : a >= 1e7 ? 1 : 2) + 'M' : a >= 1e3 ? (a / 1e3).toFixed(a >= 1e4 ? 0 : 1) + 'K' : a.toFixed(0)); };
export const digits = (step) => Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
export const span = (ms) => { const s = Math.round(ms / 1000), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return s < 60 ? s + ' sec' : h ? h + ' h' + (m ? ' ' + m + ' min' : '') : m + ' min' + (s % 60 ? ' ' + s % 60 + ' sec' : ''); };
const nice = (min, base) => { let k = 10 ** Math.floor(Math.log10(Math.max(min, base))); for (;;) { for (const f of [1, 2, 5]) if (f * k >= min * 0.9999 && f * k >= base * 0.9999) return Number((f * k).toPrecision(1)); k *= 10; } };

/* The candles on the screen: n of them, up to the time `end`, or up to the newest if end is null. */
export const visible = (bars, n, end) => (end === null ? bars : bars.filter((b) => b.t <= end)).slice(-n);
/* The time at which the screen ends if somebody asks for `want`: never older than what is loaded, and null, which
   follows the market, once it reaches the newest. */
export function stop(bars, n, want) {
  const t = Math.max(bars[Math.min(n, bars.length) - 1].t, want);
  return t >= bars[bars.length - 1].t ? null : t;
}
/* Exponential moving average of the closes, null until it has seen n candles. */
export function ema(bars, n) {
  let e; return bars.map((b, i) => { e = i ? e + (b.c - e) * 2 / (n + 1) : b.c; return i < n - 1 ? null : e; });
}

/* Where a time and a price are on the chart, and back. list: the candles, n: room for how many,
   tf: their length, cw: width, top and ph: where the prices begin and how high they are, base: the
   smallest step. The candles fill the height. The price range stands still (old.view) until the price
   needs more room, or far less. end: where the last candle's place is, by default at the last one. */
export const AHEAD = 5;   /* empty places after the newest candle */
export function scale(list, n, tf, cw, top, ph, base, old, end = list[list.length - 1].t) {
  const bw = cw / (n + AHEAD), t0 = end - (n - 1) * tf, most = Math.max(8, Math.floor(ph / 23)), k = tf + ' ' + ph + ' ' + n;
  let lo = Infinity, hi = -Infinity; for (const b of list) { lo = Math.min(lo, b.l); hi = Math.max(hi, b.h); }
  const need = Math.max((hi - lo) * 1.12, base * most * 0.6), step = nice(need / most, base), fit = Math.ceil(need / step) + 2; let v = old;
  if (!v || v.k !== k || hi > v.hi - v.step * 0.1 || lo < v.lo + v.step * 0.1 || fit * step < v.rows * v.step * 0.75) {
    const up = Math.ceil(((hi + lo) / 2 + step * fit / 2) / step); v = { k, step, rows: fit, hi: Number((up * step).toPrecision(12)), lo: (up - fit) * step };
  }
  const rows = v.rows, rh = ph / rows;
  return { view: v, step: v.step, bw, t0, rows, rh, cw, top, ph,
    X: (t) => (t - t0) / tf * bw, Y: (p) => top + (v.hi - p) / v.step * rh,
    time: (x) => t0 + x / bw * tf, price: (y) => v.hi - (y - top) / rh * v.step,
    row: (p) => { const r = Math.floor((v.hi - p) / v.step - 1e-7); return r >= 0 && r < rows ? r : -1; },
    low: (r) => v.hi - (r + 1) * v.step };
}

/* For each row: how much waits there (null where the order book isn't known), and how much was
   bought and sold. */
export function ladder(m, s) {
  const wait = new Array(s.rows).fill(0), done = Array.from({ length: s.rows }, () => [0, 0]);
  for (const side of [m.bids, m.asks]) for (const [p, q] of side) { const r = s.row(p + s.step * 1e-6); if (r >= 0) wait[r] += p * q; }
  for (const [i, [b, a]] of m.prof) { const r = s.row((i + 0.5) * m.base); if (r >= 0) { done[r][0] += b; done[r][1] += a; } }
  return { done, wait: wait.map((x, r) => m.knows(s.low(r)) && m.knows(s.low(r) + s.step) ? x : null) };
}

/* Bought and sold in the last minute. The oldest candle counts as far as it reaches into it. */
export function lastMinute(s5, now) {
  const from = now - 60e3; let b = 0, s = 0;
  for (const x of s5.slice(-14)) { const part = Math.min(1, Math.max(0, (x.t + 5000 - from) / 5000)); b += x.b * part; s += x.s * part; }
  return [b, s];
}

/* What waits within 0.1% of the price, to buy and to sell. Null if not all of that is known. */
export function near(m) {
  const [bb, ba] = m.best(), mid = (bb + ba) / 2; let b = 0, s = 0;
  if (!m.knows(mid * 0.999) || !m.knows(mid * 1.001)) return null;
  for (const [p, q] of m.bids) if (p > mid * 0.999) b += p * q;
  for (const [p, q] of m.asks) if (p < mid * 1.001) s += p * q;
  return [b, s];
}
