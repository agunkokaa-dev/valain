/* The Live market page (P10.2): draws the market of feed.mjs and handles the controls. */
import { COINS, LiveFeed, Market, S5 } from '/static/feed.mjs';
import { look } from '/static/backup.js';

const $ = (id) => document.getElementById(id), all = (s) => [...document.querySelectorAll(s)];
const store = { get(k) { try { return localStorage.getItem('valain-' + k); } catch { return null; } }, set(k, v) { try { localStorage.setItem('valain-' + k, v); } catch {} } };
const TFS = { s5: ['5 sec', S5, '5-second candles'], m1: ['1 min', 60e3, '1-minute candles'], m5: ['5 min', 300e3, '5-minute candles'] };
const HELP = { look: 'Move over the chart to read price and time', line: 'Drag on the chart to draw a line', level: 'Click a price to mark it', zone: 'Drag on the chart to mark a zone', measure: 'Drag to measure a move' };
const BUY = '#9682ff', SELL = '#f4f2fb', TEXT = '#f4f2fb', SOFT = '#aaa6bb', GRID = '#1a1822', LINE = '#2f2b3b', LILAC = '#a99bff', FILL = '#5b3df5', WARN = '#ff9b45';
const HEAT = ['#120e26', '#1b1540', '#271d63', '#362893', '#4a37c9'], BID = '#33278f', ASK = '#4a4652';

/* Drawings are kept by coin and candle length, as points in time and price. They stay in this page:
   nothing sends or saves them. */
const ui = { coin: COINS[store.get('coin')] ? store.get('coin') : 'BTC', tf: TFS[store.get('tf')] ? store.get('tf') : 's5', n: 120, state: 'wait',
  tool: 'look', hidden: false, off: {}, shut: {}, draw: {}, tmp: null, ruler: null, mouse: null, view: null, cache: new Map(), ref: 1, geo: null };
/* For looking in from outside, as the check against Binance's own candles does */
export const live = { market: null, feed: null, ui };
let M;

const money = (v) => { const a = Math.abs(v), s = v < 0 ? '−' : ''; return s + '$' + (a >= 1e9 ? (a / 1e9).toFixed(2) + 'B' : a >= 1e6 ? (a / 1e6).toFixed(a >= 1e8 ? 0 : a >= 1e7 ? 1 : 2) + 'M' : a >= 1e3 ? (a / 1e3).toFixed(a >= 1e4 ? 0 : 1) + 'K' : a.toFixed(0)); };
const digits = (step) => Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
const px = (p, d = digits(M.tick || 0.01)) => p.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const hms = (t, s = true) => new Date(t).toLocaleTimeString('en-GB', s ? {} : { hour: '2-digit', minute: '2-digit' });
const day = (t) => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
const span = (ms) => { const s = Math.round(ms / 1000), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return s < 60 ? s + ' sec' : h ? h + ' h' + (m ? ' ' + m + ' min' : '') : m + ' min' + (s % 60 ? ' ' + s % 60 + ' sec' : ''); };
const set = (id, s) => { const e = $(id); if (e.textContent !== s) e.textContent = s; };
const press = (e, on) => e.setAttribute('aria-pressed', String(on));

/* ---------- the feed ---------- */
function status(s) {
  ui.state = s; document.body.dataset.state = s;
  set('status', { wait: 'Connecting', live: 'Live', none: 'No data' }[s]);
  $('nodata').hidden = s !== 'none';
  if (s === 'none') set('why', M.last ? 'The connection to Binance is lost. Trying again. The candles behind this are old.' : 'Binance can’t be reached. Trying again.');
  side(); soon();
}
function start(coin) {
  if (live.feed) live.feed.stop();
  ui.coin = coin; store.set('coin', coin); fresh();
  M = live.market = new Market(coin);
  set('bigcap', 'Big buy, big sell: from ' + money(COINS[coin]));
  status('wait');
  const mine = M; live.feed = new LiveFeed(M, (s) => { if (mine === M) status(s); });
}
function fresh() { ui.view = null; ui.cache.clear(); ui.mouse = ui.tmp = ui.ruler = null; }

/* ---------- drawing ---------- */
const cv = $('c'), g = cv.getContext('2d');
const nice = (min, base) => { let k = 10 ** Math.floor(Math.log10(Math.max(min, base))); for (;;) { for (const f of [1, 2, 5]) if (f * k >= min * 0.9999 && f * k >= base * 0.9999) return Number((f * k).toPrecision(1)); k *= 10; } };
const font = (weight, size) => { g.font = weight + ' ' + size + 'px "IBM Plex Sans",system-ui,sans-serif'; };
function text(s, x, y, color, align = 'left', weight = 400, size = 13) { font(weight, size); g.fillStyle = color; g.textAlign = align; g.textBaseline = 'middle'; g.fillText(s, x, y); }
function path(color, width, dash, points) { g.setLineDash(dash); g.strokeStyle = color; g.lineWidth = width; g.beginPath(); for (const [i, [x, y]] of points.entries()) g[i ? 'lineTo' : 'moveTo'](x, y); g.stroke(); g.setLineDash([]); }
function box(o, fill, line, X, Y) { const x = X(o.a[0]), y = Y(o.a[1]), w = X(o.b[0]) - x, h = Y(o.b[1]) - y; g.fillStyle = fill; g.fillRect(x, y, w, h); g.strokeStyle = line; g.lineWidth = 1; g.strokeRect(x, y, w, h); }
function tag(s, x, y, w, fill, ink, edge, weight = 600) { g.fillStyle = fill; g.fillRect(x, y - 10, w, 20); if (edge) { g.strokeStyle = edge; g.lineWidth = 1; g.strokeRect(x + 0.5, y - 9.5, w - 1, 19); } text(s, x + 5, y, ink, 'left', weight); }
const mine = () => ui.draw[ui.coin + ui.tf] || [];

function draw() {
  const area = cv.getBoundingClientRect(), dpr = Math.min(2, devicePixelRatio || 1), W = Math.floor(area.width), H = Math.floor(area.height);
  if (W < 50 || H < 50) return;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); ui.view = null; }
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); ui.geo = null;
  const bars = M[ui.tf], tf = TFS[ui.tf][1];
  set('title', ui.coin + ' perpetual, ' + TFS[ui.tf][2]);
  if (!bars.length || !M.base) { set('ohlc', ''); if (ui.state === 'wait') text('Loading the last minutes', W / 2, H / 2, SOFT, 'center', 500, 15); return; }
  const wide = W > 760, axisW = wide ? 78 : 66, waitW = wide ? 116 : 80, doneW = wide ? 126 : 0, cw = W - axisW - waitW - doneW - (wide ? 24 : 12);
  const top = 22, timeH = 22, sumH = Math.round(Math.max(84, H * 0.18)), ph = H - top - timeH - sumH - 10, cy = top + ph + 10;
  const list = bars.slice(-ui.n), bw = cw / (ui.n + 2), t0 = list[list.length - 1].t - (ui.n - 1) * tf, X = (t) => (t - t0) / tf * bw;
  /* The price range stands still until the price needs more room, or far less. */
  let lo = Infinity, hi = -Infinity; for (const b of list) { lo = Math.min(lo, b.l); hi = Math.max(hi, b.h); }
  const rows = Math.max(8, Math.floor(ph / 21)), rh = ph / rows, need = Math.max((hi - lo) * 1.12, M.base * rows * 0.6), step = nice(need / rows, M.base), k = ui.tf + rows + ui.n;
  let v = ui.view;
  if (!v || v.k !== k || hi > v.hi - v.step * 0.4 || lo < v.lo + v.step * 0.4 || need * 1.3 < v.step * rows && step < v.step) {
    const up = Math.ceil(((hi + lo) / 2 + step * rows / 2) / step); v = ui.view = { k, step, hi: Number((up * step).toPrecision(12)), lo: (up - rows) * step }; ui.cache.clear();
  }
  const Y = (p) => top + (v.hi - p) / v.step * rh, rowOf = (p) => Math.floor((v.hi - p) / v.step - 1e-7), d = digits(v.step);
  ui.geo = { cw, top, ph, time: (x) => t0 + x / bw * tf, price: (y) => v.hi - (y - top) / rh * v.step };
  const gap = [15e3, 30e3, 60e3, 120e3, 300e3, 600e3, 900e3, 1800e3, 3600e3, 7200e3, 14400e3, 28800e3, 86400e3].find((x) => x / tf * bw > 110) || 864e5, shift = new Date().getTimezoneOffset() * 6e4, times = [];
  for (let t = Math.ceil((t0 - shift) / gap) * gap + shift; X(t) < cw - 26; t += gap) if (X(t) > 26) times.push(t);

  /* waiting orders over time */
  const now = M.now(), cells = [];
  for (const b of list) {
    let c = ui.cache.get(b.t);
    if (c === undefined) {
      let n = 0; const a = new Float32Array(rows);
      for (let t = b.t; t < b.t + tf; t += S5) { const col = M.cols.get(t); if (!col) continue; n++; for (let i = 0; i < col.a.length; i++) if (col.a[i]) { const r = rowOf((col.lo + i + 0.5) * M.base); if (r >= 0 && r < rows) a[r] += col.a[i] / col.n; } }
      c = n ? a.map((x) => x / n) : null;
      if (b.t + tf < now - 6000) ui.cache.set(b.t, c);
    }
    cells.push(c);
  }
  const every = []; for (const c of cells) if (c) for (const x of c) if (x > 0) every.push(x);
  if (every.length) { every.sort((a, b) => a - b); ui.ref = every[Math.floor(every.length * 0.985)] || 1; }
  g.save(); g.beginPath(); g.rect(0, top, cw, ph); g.clip();
  g.fillStyle = GRID; for (const t of times) g.fillRect(Math.round(X(t)), top, 1, ph); for (let r = 5; r < rows; r += 5) g.fillRect(0, Math.round(top + r * rh), cw, 1);
  if (!ui.off.heat) cells.forEach((c, i) => { if (!c) return; const x = Math.round(X(list[i].t)), w = Math.round(X(list[i].t + tf)) - x; for (let r = 0; r < rows; r++) { const s = c[r] / ui.ref; if (s > 0.2) { const y = Math.round(top + r * rh); g.fillStyle = HEAT[s < 0.35 ? 0 : s < 0.5 ? 1 : s < 0.7 ? 2 : s < 0.9 ? 3 : 4]; g.fillRect(x, y, w, Math.round(top + (r + 1) * rh) - y); } } });
  /* candles */
  const body = Math.max(1, bw * 0.69);
  for (const b of list) {
    const x = X(b.t) + bw / 2, color = b.c >= b.o ? BUY : SELL, y = Y(Math.max(b.o, b.c)), h = Math.max(1.4, Math.abs(Y(b.o) - Y(b.c)));
    g.fillStyle = color; g.fillRect(x - 0.65, Y(b.h), 1.3, Math.max(1, Y(b.l) - Y(b.h)));
    g.fillStyle = '#000'; g.fillRect(x - body / 2 - 0.5, y - 0.5, body + 1, h + 1); g.fillStyle = color; g.fillRect(x - body / 2, y, body, h);
  }
  /* big trades and forced closes */
  if (!ui.off.big) for (const e of M.bigs.filter((e) => e.T >= t0).sort((a, b) => b.usd - a.usd).slice(0, tf === S5 ? 60 : 15).reverse()) {
    g.beginPath(); g.arc(X(e.T), Y(e.p), Math.min(14, 4.5 + 4 * Math.sqrt(e.usd / COINS[ui.coin] - 0.6)), 0, 7); g.fillStyle = e.sell ? 'rgba(244,242,251,.88)' : 'rgba(150,130,255,.88)'; g.fill(); g.lineWidth = 1.5; g.strokeStyle = '#000'; g.stroke();
  }
  if (!ui.off.liq) for (const e of M.liqs) if (e.T >= t0) { const x = X(e.T), y = Y(e.p); g.beginPath(); g.moveTo(x, y - 7); g.lineTo(x + 7, y); g.lineTo(x, y + 7); g.lineTo(x - 7, y); g.closePath(); g.fillStyle = '#000'; g.fill(); g.lineWidth = 2; g.strokeStyle = WARN; g.stroke(); }
  const ly = Y(M.last); path(LILAC, 1, [4, 4], [[0, ly], [cw, ly]]);
  /* what the human drew */
  const drawn = (ui.hidden ? [] : mine()).concat(ui.tmp && ui.tmp.k !== 'measure' ? [ui.tmp] : []), ruler = ui.tmp && ui.tmp.k === 'measure' ? ui.tmp : ui.ruler;
  for (const o of drawn) if (o.k === 'zone') box(o, 'rgba(244,242,251,.13)', SELL, X, Y); else path(SELL, 1.6, [], o.k === 'line' ? [[X(o.a[0]), Y(o.a[1])], [X(o.b[0]), Y(o.b[1])]] : [[0, Y(o.b[1])], [cw, Y(o.b[1])]]);
  if (ruler) {
    box(ruler, 'rgba(122,99,255,.24)', LILAC, X, Y);
    const c = (ruler.b[1] / ruler.a[1] - 1) * 100, s = (c < 0 ? '−' : '+') + Math.abs(c).toFixed(3) + '% in ' + span(Math.abs(ruler.b[0] - ruler.a[0])), y1 = Math.min(Y(ruler.a[1]), Y(ruler.b[1])), y2 = Math.max(Y(ruler.a[1]), Y(ruler.b[1]));
    font(600, 13); const w = g.measureText(s).width + 10, x = Math.max(4, Math.min(cw - w - 4, (X(ruler.a[0]) + X(ruler.b[0]) - w) / 2)); tag(s, x, y1 > top + 28 ? y1 - 16 : y2 + 16, w, '#17151f', TEXT, '#6a647d');
  }
  const m = ui.mouse && ui.mouse.x <= cw && ui.mouse.y >= top && ui.mouse.y <= top + ph ? ui.mouse : null;
  if (m) { path('#8d889f', 1, [3, 4], [[0, m.y], [cw, m.y]]); path('#8d889f', 1, [3, 4], [[m.x, top], [m.x, top + ph]]); }
  g.restore();
  if (ui.state === 'live' && !ui.off.heat && M.cols.size < 24 && cw > 480) tag('The map fills in from now on: Binance keeps no history of waiting orders', 6, top + ph - 16, 452, '#000', SOFT, null, 400);

  /* the ladder: the same rows as the chart */
  const ax = cw + (wide ? 8 : 5), wx = ax + axisW, dx = wx + waitW + 8, wait = new Float64Array(rows), done = Array.from({ length: rows }, () => [0, 0]);
  const [bb, ba] = M.best(), mid = (bb + ba) / 2 || M.last;
  for (const sideOf of [M.bids, M.asks]) for (const [p, q] of sideOf) { const r = rowOf(p + v.step * 1e-6); if (r >= 0 && r < rows) wait[r] += p * q; }
  for (const [i, [b, s]] of M.prof) { const r = rowOf((i + 0.5) * M.base); if (r >= 0 && r < rows) { done[r][0] += b; done[r][1] += s; } }
  const mw = Math.max(...wait, 1), md = Math.max(...done.map((x) => x[0] + x[1]), 1), taken = [ly, ...drawn.filter((o) => o.k === 'level').map((o) => Y(o.b[1])), ...(m ? [m.y] : [])];
  text('Price', ax, 9, SOFT, 'left', 400, 12); text(wide ? 'Waiting orders' : 'Waiting', wx, 9, SOFT, 'left', 400, 12); if (doneW) text(M.since ? 'Traded since ' + hms(M.since, false) : 'Traded', dx, 9, SOFT, 'left', 400, 12);
  for (let r = 0; r < rows; r++) {
    const y = top + r * rh, c = y + rh / 2, p = v.hi - (r + 1) * v.step;
    if (!taken.some((t) => Math.abs(t - c) < 18)) text(px(p, d), ax, c, SOFT);
    if (wait[r]) { g.fillStyle = v.hi - (r + 0.5) * v.step > mid ? ASK : BID; g.fillRect(wx, y + 1, (waitW - 4) * wait[r] / mw, rh - 2); text(money(wait[r]), wx + 5, c, TEXT); }
    const [b, s] = done[r]; if (doneW && b + s) { const w = doneW / md; g.fillStyle = BID; g.fillRect(dx, y + 1, b * w, rh - 2); g.fillStyle = ASK; g.fillRect(dx + b * w, y + 1, s * w, rh - 2); text(money(b + s), dx + 5, c, TEXT); }
  }
  for (const o of drawn) if (o.k === 'level') tag(px(o.b[1]), ax - 4, Y(o.b[1]), axisW, '#000', TEXT, TEXT);
  tag(px(M.last), ax - 4, ly, axisW, FILL, '#fff', null, 700);
  if (m) tag(px(ui.geo.price(m.y)), ax - 4, m.y, axisW, '#2f2b3b', '#fff');

  /* buyers minus sellers, added up over the visible candles */
  let sum = 0; const line = list.map((b) => (sum += b.b - b.s)), mx = Math.max(0, ...line), mn = Math.min(0, ...line), C = (x) => cy + 28 + (mx - x) / (mx - mn || 1) * (sumH - 32), ink = sum < 0 ? SELL : LILAC, words = 'more ' + (sum < 0 ? 'sold than bought' : 'bought than sold');
  g.fillStyle = LINE; g.fillRect(0, cy, W, 1); text('Buyers minus sellers, added up', 0, cy + 14, SOFT);
  const at = (i) => X(list[i].t) + bw / 2, points = line.map((x, i) => [at(i), C(x)]);
  g.save(); g.beginPath(); g.rect(0, cy, cw, sumH + 4); g.clip(); g.beginPath(); g.moveTo(at(0), C(0)); for (const [x, y] of points) g.lineTo(x, y); g.lineTo(at(list.length - 1), C(0)); g.closePath(); g.fillStyle = sum < 0 ? '#2b2832' : '#1d1740'; g.fill();
  path('#6a647d', 1, [], [[0, C(0)], [cw, C(0)]]); path(sum < 0 ? SELL : BUY, 2, [], points); g.restore();
  text(money(Math.abs(sum)), ax, cy + (wide ? 34 : 40), ink, 'left', 700, wide ? 26 : 20);
  if (wide) text(words + ' in these ' + span(list.length * tf), ax, cy + 60, SOFT, 'left', 400, 14); else { text(words.split(' than ')[0], ax, cy + 60, SOFT); text('than ' + words.split(' than ')[1], ax, cy + 76, SOFT); }
  for (const t of times) if (!m || Math.abs(X(t) - m.x) > 60) text(hms(t, tf < 6e4 && gap < 6e4), X(t), H - timeH / 2, SOFT, 'center');
  if (m) { const s = hms(ui.geo.time(m.x), tf < 6e4); font(600, 13); const w = g.measureText(s).width + 10; tag(s, Math.max(0, Math.min(cw - w, m.x - w / 2)), H - timeH / 2, w, '#2f2b3b', '#fff'); }

  const b = m ? list[Math.max(0, Math.min(list.length - 1, Math.floor((m.x - X(list[0].t)) / bw)))] : list[list.length - 1];
  set('ohlc', (m ? [hms(b.t, tf < 6e4)] : []).concat('Open ' + px(b.o), 'High ' + px(b.h), 'Low ' + px(b.l), 'Close ' + px(b.c), 'Buyers ' + money(b.b), 'Sellers ' + money(b.s)).join('   '));
}

/* ---------- numbers and trades ---------- */
/* Without a connection these say nothing: an old price must never look like a live one. */
function side() {
  const on = ui.state === 'live', put = (id, ok, s) => set(id, on && ok ? s() : '–'), now = M.now();
  put('last', M.last, () => px(M.last)); document.title = (on ? px(M.last) + ' ' + ui.coin : ui.coin + ', ' + $('status').textContent.toLowerCase()) + ', Valain';
  put('chg', M.chg !== null, () => (M.chg < 0 ? '−' : '+') + Math.abs(M.chg).toFixed(2) + '%'); $('chg').className = M.chg >= 0 ? 'buy' : '';
  put('fund', M.fund !== null, () => (M.fund < 0 ? '−' : '') + Math.abs(M.fund * 100).toFixed(4) + '%');
  const s = Math.max(0, M.next - now) / 1000; set('fundcap', on && M.next ? 'Funding in ' + Math.floor(s / 3600) + 'h ' + String(Math.floor(s / 60) % 60).padStart(2, '0') + 'm' : 'Funding');
  put('vol', M.vol, () => money(M.vol));
  let b = 0, l = 0; for (const x of M.s5.slice(-14)) if (x.t > now - 65e3) { b += x.b; l += x.s; }
  put('mb', true, () => 'Buyers ' + money(b)); put('ms', true, () => 'Sellers ' + money(l)); $('mbi').style.width = (b + l ? b / (b + l) * 100 : 50) + '%';
  const [bb, ba] = M.best(), mid = (bb + ba) / 2; let x = 0, y = 0;
  for (const [p, q] of M.bids) if (p > mid * 0.999) x += p * q; for (const [p, q] of M.asks) if (p < mid * 1.001) y += p * q;
  put('wb', bb, () => 'To buy ' + money(x)); put('ws', bb, () => 'To sell ' + money(y)); $('wbi').style.width = (x + y ? x / (x + y) * 100 : 50) + '%';
  set('clock', day(Date.now()) + ', ' + hms(Date.now(), false));
  idea(); tape();
}
function tape() {
  const el = $('rows'), n = Math.floor(el.clientHeight / 25), out = M.tape.slice(-n).reverse();
  while (el.children.length < n) { const r = document.createElement('div'); r.append(...Array.from({ length: 4 }, () => document.createElement('span'))); el.append(r); }
  while (el.children.length > n) el.lastChild.remove();
  [...el.children].forEach((r, i) => {
    const e = out[i], c = r.children; r.className = 'row' + (e ? (e.sell ? ' s' : ' b') + (e.big || e.liq ? ' big' : '') : '');
    [e ? hms(e.T) : '', e ? px(e.p) : '', e ? (e.liq ? 'Forced ' : '') + (e.sell ? 'Sell' : 'Buy') : '', e ? money(e.usd) : ''].forEach((s, j) => { if (c[j].textContent !== s) c[j].textContent = s; });
  });
}

/* ---------- saving an idea ---------- */
/* Only with a live price: it is saved with the idea, and an old one would be wrong. */
let saving = false;
const CANDLE = { s5: '5s', m1: '1m', m5: '5m' };
function idea() {
  const on = ui.state === 'live' && M.last > 0;
  set('with', on ? 'Saved with it: ' + ui.coin + ' at ' + px(M.last) + ', ' + day(Date.now()) + ', ' + hms(Date.now(), false) : 'Without live data nothing can be saved.');
  $('save').disabled = !on || saving || !$('why-text').value.trim();
}
$('why-text').oninput = idea;
$('save').onclick = async () => {
  const sent = { coin: ui.coin, price: M.last, candle: CANDLE[ui.tf], reason: $('why-text').value }, shown = ui.coin + ' at ' + px(M.last); saving = true; set('notsaved', ''); idea();
  try {
    const r = await fetch('/api/ideas', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(sent) }), j = await r.json();
    if (!r.ok) throw Error(j.error);
    set('savedas', 'Saved as idea ' + j.number); set('savedat', shown + ', ' + day(Date.parse(j.time)) + ', ' + hms(Date.parse(j.time), false));
    $('why-text').value = ''; $('writing').hidden = true; $('saved').hidden = false; $('savedas').focus(); look();
  } catch (e) { set('notsaved', e.message.startsWith('Not saved') || e.message.startsWith('This is') ? e.message : 'Not saved: the Valain app doesn’t answer. Is its window still open?'); }
  saving = false; idea();
};
$('another').onclick = () => { $('saved').hidden = true; $('writing').hidden = false; $('why-text').focus(); };

/* ---------- controls ---------- */
function controls() {
  for (const e of $('coins').children) press(e, e.dataset.k === ui.coin);
  for (const e of $('lengths').children) press(e, e.dataset.k === ui.tf);
  for (const e of all('[data-tool]')) press(e, e.dataset.tool === ui.tool);
  for (const e of all('[data-layer]')) press(e, !ui.off[e.dataset.layer]);
  for (const e of all('[data-panel]')) { const open = !ui.shut[e.dataset.panel]; press(e, open); $('p-' + e.dataset.panel).hidden = !open; }
  $('side').hidden = ['idea', 'now', 'trades'].every((k) => ui.shut[k]);
  press($('hide'), ui.hidden); set('help', HELP[ui.tool]); cv.classList.toggle('draws', ui.tool !== 'look');
  soon();
}
function choices(id, items, pick) {
  $(id).replaceChildren(...items.map(([k, label]) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.dataset.k = k; b.onclick = () => { pick(k); controls(); }; return b; }));
}
choices('coins', Object.keys(COINS).map((k) => [k, k]), (k) => { if (k !== ui.coin) start(k); });
choices('lengths', Object.entries(TFS).map(([k, v]) => [k, v[0]]), (k) => { ui.tf = k; store.set('tf', k); fresh(); });
for (const e of all('[data-tool]')) e.onclick = () => { ui.tool = e.dataset.tool; ui.tmp = ui.ruler = null; controls(); };
for (const e of all('[data-layer]')) e.onclick = () => { ui.off[e.dataset.layer] = !ui.off[e.dataset.layer]; controls(); };
for (const e of all('[data-panel]')) e.onclick = () => { ui.shut[e.dataset.panel] = !ui.shut[e.dataset.panel]; controls(); side(); };
$('undo').onclick = () => { ui.draw[ui.coin + ui.tf] = mine().slice(0, -1); ui.ruler = null; soon(); };
$('wipe').onclick = () => { ui.draw[ui.coin + ui.tf] = []; ui.ruler = null; soon(); };
$('hide').onclick = () => { ui.hidden = !ui.hidden; controls(); };

/* A point of the chart as time and price, kept inside the candles */
const point = (e) => { const o = ui.geo; return [o.time(Math.max(0, Math.min(o.cw, e.offsetX))), o.price(Math.max(o.top, Math.min(o.top + o.ph, e.offsetY)))]; };
let from = null;
cv.onpointerdown = (e) => {
  if (ui.tool === 'look' || !ui.geo || e.button || e.offsetX > ui.geo.cw || e.offsetY > ui.geo.top + ui.geo.ph) return;
  try { cv.setPointerCapture(e.pointerId); } catch {}
  const a = point(e); from = [e.offsetX, e.offsetY]; ui.tmp = { k: ui.tool, a, b: a }; ui.ruler = null; ui.hidden = false; controls();
};
cv.onpointermove = (e) => { ui.mouse = { x: e.offsetX, y: e.offsetY }; if (ui.tmp && ui.geo) ui.tmp.b = point(e); soon(); };
cv.onpointerup = (e) => {
  const t = ui.tmp; if (!t) return; ui.tmp = null;
  const real = t.k === 'level' || Math.abs(e.offsetX - from[0]) + Math.abs(e.offsetY - from[1]) > 6;
  if (real && t.k === 'measure') ui.ruler = t; else if (real) ui.draw[ui.coin + ui.tf] = mine().concat([t]);
  soon();
};
cv.onpointercancel = () => { ui.tmp = null; ui.mouse = null; soon(); };
cv.onpointerleave = () => { if (!ui.tmp) { ui.mouse = null; soon(); } };
cv.addEventListener('wheel', (e) => { e.preventDefault(); ui.n = Math.round(Math.max(40, Math.min(300, ui.n * (e.deltaY > 0 ? 1.12 : 0.89)))); ui.view = null; ui.cache.clear(); soon(); }, { passive: false });
addEventListener('resize', () => { soon(); side(); });

let queued = false; function soon() { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; draw(); }); } }
start(ui.coin); controls();
setInterval(() => { if (M.bookOk && M.base) M.sample(M.now()); }, 1000);
let n = 0; setInterval(() => { if (document.hidden || ui.state === 'none') return; soon(); if (++n % 2 === 0) side(); }, 125);
