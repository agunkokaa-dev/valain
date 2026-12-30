/* The Live market page (P10.2): draws the market of feed.mjs and handles the controls. */
import { COINS, LiveFeed, Market, S5 } from '/static/feed.mjs';
import { look } from '/static/backup.js';
import { DATA, FIELDS, along, badge, left, missing, reason, room } from '/static/words.mjs';
import { AHEAD, digits, ema, ladder, lastMinute, money, near, scale, span, stop, visible } from '/static/scale.mjs';

const $ = (id) => document.getElementById(id), all = (s) => [...document.querySelectorAll(s)];
const store = { get(k) { try { return localStorage.getItem('valain-' + k); } catch { return null; } }, set(k, v) { try { localStorage.setItem('valain-' + k, v); } catch {} } };
const TFS = { s5: ['5 sec', S5, '5-second candles'], m1: ['1 min', 60e3, '1-minute candles'], m5: ['5 min', 300e3, '5-minute candles'] };
const HELP = { look: 'Drag to look back, scroll to zoom, double-click to come back to now', line: 'Drag on the chart to draw a line', level: 'Click a price to mark it', zone: 'Drag on the chart to mark a zone', measure: 'Drag to measure a move' };
const BUY = '#9682ff', SELL = '#f4f2fb', TEXT = '#f4f2fb', SOFT = '#aaa6bb', GRID = '#1a1822', LINE = '#2f2b3b', LILAC = '#a99bff', FILL = '#5b3df5', WARN = '#ff9b45';
const HEAT = ['#120e26', '#1b1540', '#271d63', '#362893', '#4a37c9'], BID = '#33278f', ASK = '#4a4652';
const AVERAGES = [[20, '#4fd1c5'], [50, '#ff7ab8']];   /* the same colours are in app.css */
/* What was switched on and off is remembered. The candles start without the map and the ladder. */
const kept = (k, start) => { try { return { ...start, ...JSON.parse(store.get(k)) }; } catch { return start; } };

/* Drawings are kept by coin and candle length, as points in time and price. They stay in this page:
   nothing sends or saves them. */
const ui = { coin: COINS[store.get('coin')] ? store.get('coin') : 'BTC', tf: TFS[store.get('tf')] ? store.get('tf') : 'm1', n: 120, end: null, state: 'wait',
  tool: 'look', hidden: false, off: kept('off', { heat: true, ladder: true }), shut: kept('shut', {}), draw: {}, tmp: null, ruler: null, mouse: null, view: null, cache: new Map(), ref: 1, geo: null };
/* For looking in from outside, as the check against Binance's own candles does */
export const live = { market: null, feed: null, ui };
let M;

const px = (p, d = digits(M.tick || 0.01)) => p.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const hms = (t, s = true) => new Date(t).toLocaleTimeString('en-GB', s ? {} : { hour: '2-digit', minute: '2-digit' });
const day = (t) => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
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
/* end: the time at which the screen ends, or null to follow the market */
function fresh() { ui.view = ui.end = null; ui.cache.clear(); ui.mouse = ui.tmp = ui.ruler = null; }

/* ---------- drawing ---------- */
const cv = $('c'), g = cv.getContext('2d');
const font = (weight, size) => { g.font = weight + ' ' + size + 'px "IBM Plex Sans",system-ui,sans-serif'; };
function text(s, x, y, color, align = 'left', weight = 400, size = 13) { font(weight, size); g.fillStyle = color; g.textAlign = align; g.textBaseline = 'middle'; g.fillText(s, x, y); }
function path(color, width, dash, points) { g.setLineDash(dash); g.strokeStyle = color; g.lineWidth = width; g.beginPath(); for (const [i, [x, y]] of points.entries()) g[i ? 'lineTo' : 'moveTo'](x, y); g.stroke(); g.setLineDash([]); }
function box(o, fill, line, X, Y) { const x = X(o.a[0]), y = Y(o.a[1]), w = X(o.b[0]) - x, h = Y(o.b[1]) - y; g.fillStyle = fill; g.fillRect(x, y, w, h); g.strokeStyle = line; g.lineWidth = 1; g.strokeRect(x, y, w, h); }
function tag(s, x, y, w, fill, ink, edge, weight = 600) { g.fillStyle = fill; g.fillRect(x, y - 10, w, 20); if (edge) { g.strokeStyle = edge; g.lineWidth = 1; g.strokeRect(x + 0.5, y - 9.5, w - 1, 19); } text(s, x + 5, y, ink, 'left', weight); }
const mine = () => ui.draw[ui.coin + ui.tf] || [];

function draw() {
  const area = cv.getBoundingClientRect(), dpr = Math.min(3, devicePixelRatio || 1), W = Math.floor(area.width), H = Math.floor(area.height);
  if (W < 50 || H < 50) return;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); ui.view = null; }
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); ui.geo = null;
  const bars = M[ui.tf], tf = TFS[ui.tf][1], on = (k) => !ui.off[k];
  set('title', ui.coin + ' perpetual, ' + TFS[ui.tf][2]); $('back').hidden = ui.end === null;
  if (!bars.length || !M.base) { set('ohlc', ''); if (ui.state === 'wait') text('Loading the last minutes', W / 2, H / 2, SOFT, 'center', 500, 15); return; }
  const wide = W > 760, steps = on('ladder'), axisW = wide ? 78 : 66, waitW = steps ? wide ? 116 : 80 : 0, doneW = steps && wide ? 126 : 0, cw = W - axisW - waitW - doneW - (doneW ? 24 : steps ? 12 : 6);
  const top = 22, timeH = 22, volH = on('vol') ? Math.round(Math.max(56, H * 0.13)) : 0, sumH = on('sum') ? Math.round(Math.max(72, H * 0.15)) : 0, ph = H - top - timeH - volH - sumH - 6, vy = top + ph + 6, cy = vy + volH;
  if (ui.end !== null) ui.end = stop(bars, ui.n, ui.end);
  const list = visible(bars, ui.n, ui.end), s = scale(list, ui.n, tf, cw, top, ph, M.base, ui.view, ui.end ?? undefined), { X, Y, row, bw, t0, rows, rh, view: v } = s, d = digits(v.step), until = X(list.at(-1).t + tf);
  if (v !== ui.view) { ui.view = v; ui.cache.clear(); }
  ui.geo = s;
  const gap = [15e3, 30e3, 60e3, 120e3, 300e3, 600e3, 900e3, 1800e3, 3600e3, 7200e3, 14400e3, 28800e3, 86400e3].find((x) => x / tf * bw > 110) || 864e5, shift = new Date().getTimezoneOffset() * 6e4, times = [];
  for (let t = Math.ceil((t0 - shift) / gap) * gap + shift; X(t) < cw - 26; t += gap) if (X(t) > 26) times.push(t);
  const width = Math.max(1, Math.round(bw * 0.72)), body = width > 2 && width % 2 === 0 ? width - 1 : width, left = (b) => Math.round(X(b.t) + (bw - body) / 2);   /* whole pixels, so that candles are sharp and the wick is in the middle */

  g.save(); g.beginPath(); g.rect(0, top, cw, ph); g.clip();
  g.fillStyle = GRID; for (const t of times) g.fillRect(Math.round(X(t)), top, 1, ph); for (let r = 1; r < rows; r++) g.fillRect(0, Math.round(top + r * rh), cw, 1);
  /* waiting orders over time */
  if (on('heat')) {
    const now = M.now(), cells = [];
    for (const b of list) {
      let c = ui.cache.get(b.t);
      if (c === undefined) {
        let n = 0; const a = new Float32Array(rows);
        for (let t = b.t; t < b.t + tf; t += S5) { const col = M.cols.get(t); if (!col) continue; n++; for (let i = 0; i < col.a.length; i++) if (col.a[i]) { const r = row((col.lo + i + 0.5) * M.base); if (r >= 0) a[r] += col.a[i] / col.n; } }
        c = n ? a.map((x) => x / n) : null;
        if (b.t + tf < now - 6000) ui.cache.set(b.t, c);
      }
      cells.push(c);
    }
    const every = []; for (const c of cells) if (c) for (const x of c) if (x > 0) every.push(x);
    if (every.length) { every.sort((a, b) => a - b); ui.ref = every[Math.floor(every.length * 0.985)] || 1; }
    cells.forEach((c, i) => { if (!c) return; const x = Math.round(X(list[i].t)), w = Math.round(X(list[i].t + tf)) - x; for (let r = 0; r < rows; r++) { const h = c[r] / ui.ref; if (h > 0.2) { const y = Math.round(top + r * rh); g.fillStyle = HEAT[h < 0.35 ? 0 : h < 0.5 ? 1 : h < 0.7 ? 2 : h < 0.9 ? 3 : 4]; g.fillRect(x, y, w, Math.round(top + (r + 1) * rh) - y); } } });
  }
  /* candles */
  for (const b of list) {
    const x = left(b), y = Math.round(Y(Math.max(b.o, b.c))), h = Math.max(1, Math.round(Y(Math.min(b.o, b.c))) - y), y1 = Math.round(Y(b.h));
    if (on('heat')) { g.fillStyle = '#000'; g.fillRect(x - 1, y - 1, body + 2, h + 2); }
    g.fillStyle = b.c >= b.o ? BUY : SELL; g.fillRect(x + (body - 1) / 2, y1, 1, Math.max(1, Math.round(Y(b.l)) - y1)); g.fillRect(x, y, body, h);
  }
  /* average prices */
  const averages = on('avg') ? AVERAGES.map(([n, color]) => [n, color, ema(bars, n)]) : [], first = bars.indexOf(list[0]);
  for (const [, color, e] of averages) { const points = list.flatMap((b, i) => e[first + i] === null ? [] : [[X(b.t) + bw / 2, Y(e[first + i])]]); if (points.length) path(color, 1.5, [], points); }
  /* highest and lowest price on the screen */
  { const mark = (b, p, name, dy) => { const x = X(b.t) + bw / 2, right = x < cw / 2; text((right ? '← ' : '') + name + ' ' + px(p) + (right ? '' : ' →'), x + (right ? 4 : -4), Math.max(top + 8, Math.min(top + ph - 8, Y(p) + dy)), TEXT, right ? 'left' : 'right', 500, 12); };
    const high = list.reduce((a, b) => b.h > a.h ? b : a), low = list.reduce((a, b) => b.l < a.l ? b : a); mark(high, high.h, 'High', -7); mark(low, low.l, 'Low', 8); }
  /* big trades and forced closes: see-through, so that the candle behind stays readable */
  if (on('big')) for (const e of M.bigs.filter((e) => e.T >= t0 && X(e.T) < until).sort((a, b) => b.usd - a.usd).slice(0, tf === S5 ? 60 : 15).reverse()) {
    g.beginPath(); g.arc(X(e.T), Y(e.p), Math.min(11, 3 + 3 * Math.sqrt(e.usd / COINS[ui.coin] - 0.6)), 0, 7); g.fillStyle = e.sell ? 'rgba(244,242,251,.22)' : 'rgba(150,130,255,.3)'; g.fill(); g.lineWidth = 1.5; g.strokeStyle = e.sell ? SELL : LILAC; g.stroke();
  }
  if (on('liq')) for (const e of M.liqs) if (e.T >= t0 && X(e.T) < until) { const x = X(e.T), y = Y(e.p); g.beginPath(); g.moveTo(x, y - 6); g.lineTo(x + 6, y); g.lineTo(x, y + 6); g.lineTo(x - 6, y); g.closePath(); g.fillStyle = '#000'; g.fill(); g.lineWidth = 2; g.strokeStyle = WARN; g.stroke(); }
  const ly = Y(M.last), seen = ly >= top && ly <= top + ph; path(LILAC, 1, [4, 4], [[0, ly], [cw, ly]]);
  /* what the human drew */
  const drawn = (ui.hidden ? [] : mine()).concat(ui.tmp && ui.tmp.k !== 'measure' ? [ui.tmp] : []), ruler = ui.tmp && ui.tmp.k === 'measure' ? ui.tmp : ui.ruler;
  for (const o of drawn) if (o.k === 'zone') box(o, 'rgba(244,242,251,.13)', SELL, X, Y); else path(SELL, 1.6, [], o.k === 'line' ? [[X(o.a[0]), Y(o.a[1])], [X(o.b[0]), Y(o.b[1])]] : [[0, Y(o.b[1])], [cw, Y(o.b[1])]]);
  if (ruler) {
    box(ruler, 'rgba(122,99,255,.24)', LILAC, X, Y);
    const c = (ruler.b[1] / ruler.a[1] - 1) * 100, s = (c < 0 ? '−' : '+') + Math.abs(c).toFixed(3) + '% in ' + span(Math.abs(ruler.b[0] - ruler.a[0])), y1 = Math.min(Y(ruler.a[1]), Y(ruler.b[1])), y2 = Math.max(Y(ruler.a[1]), Y(ruler.b[1]));
    font(600, 13); const w = g.measureText(s).width + 10, x = Math.max(4, Math.min(cw - w - 4, (X(ruler.a[0]) + X(ruler.b[0]) - w) / 2)); tag(s, x, y1 > top + 28 ? y1 - 16 : y2 + 16, w, '#17151f', TEXT, '#6a647d');
  }
  g.restore();
  if (ui.state === 'live' && on('heat') && M.cols.size < 24 && cw > 480) tag('The map fills in from now on: Binance keeps no history of waiting orders', 6, top + ph - 16, 452, '#000', SOFT, null, 400);

  /* the mouse: the candle under it, and its price while it is over the prices */
  const m = ui.mouse && ui.mouse.x <= cw && ui.mouse.y >= top && ui.mouse.y <= H - timeH ? ui.mouse : null, my = m && m.y <= top + ph ? m.y : null;
  const b = m ? list[Math.max(0, Math.min(list.length - 1, Math.floor((m.x - X(list[0].t)) / bw)))] : list.at(-1), mx = m && ui.tool === 'look' && m.x < until ? X(b.t) + bw / 2 : m && m.x;

  /* the prices, and beside them the ladder: the same rows as the chart */
  const ax = cw + (wide ? 8 : 5), left4 = ui.state === 'live' && seen ? Math.max(0, Math.ceil((bars.at(-1).t + tf - M.now()) / 1000)) : null;
  const taken = [...(seen ? [ly] : []), ...(left4 === null ? [] : [ly + 20]), ...drawn.filter((o) => o.k === 'level').map((o) => Y(o.b[1])), ...(my === null ? [] : [my])];
  text('Price', ax, 9, SOFT, 'left', 400, 12);
  for (let r = 0; r < rows; r++) { const y = top + (r + (steps ? 0.5 : 1)) * rh; if (y < top + ph - 6 && !taken.some((t) => Math.abs(t - y) < 18)) text(px(steps ? s.low(r) : v.hi - (r + 1) * v.step, d), ax, y, SOFT); }
  if (steps) {
    const wx = ax + axisW, dx = wx + waitW + 8, { wait, done } = ladder(M, s), [bb, ba] = M.best(), mid = (bb + ba) / 2 || M.last;
    const mw = Math.max(...wait, 1), md = Math.max(...done.map((x) => x[0] + x[1]), 1);
    text(wide ? 'Waiting orders' : 'Waiting', wx, 9, SOFT, 'left', 400, 12); if (doneW) text(M.since ? 'Traded since ' + hms(M.since, false) : 'Traded', dx, 9, SOFT, 'left', 400, 12);
    for (let r = 0; r < rows; r++) {
      const y = top + r * rh, c = y + rh / 2;
      if (wait[r]) { g.fillStyle = v.hi - (r + 0.5) * v.step > mid ? ASK : BID; g.fillRect(wx, y + 1, (waitW - 4) * wait[r] / mw, rh - 2); text(money(wait[r]), wx + 5, c, TEXT); } else if (wait[r] === null) text('–', wx + 5, c, SOFT);
      const [b, a] = done[r]; if (doneW && b + a) { const w = doneW / md; g.fillStyle = BID; g.fillRect(dx, y + 1, b * w, rh - 2); g.fillStyle = ASK; g.fillRect(dx + b * w, y + 1, a * w, rh - 2); text(money(b + a), dx + 5, c, TEXT); }
    }
  }
  for (const o of drawn) if (o.k === 'level' && Y(o.b[1]) >= top && Y(o.b[1]) <= top + ph) tag(px(o.b[1]), ax - 4, Y(o.b[1]), axisW, '#000', TEXT, TEXT);
  if (left4 !== null) tag(Math.floor(left4 / 60) + ':' + String(left4 % 60).padStart(2, '0') + ' left', ax - 4, ly + 20, axisW, '#17151f', SOFT, null, 500);
  if (seen) tag(px(M.last), ax - 4, ly, axisW, FILL, '#fff', null, 700);

  /* how much was traded in each candle: sold on top of bought */
  if (volH) {
    const most = Math.max(...list.map((b) => b.b + b.s), 1), base = vy + volH - 4, k = (volH - 24) / most;
    g.fillStyle = LINE; g.fillRect(0, vy, W, 1); text('Traded in each candle: ' + money(b.b + b.s), 0, vy + 11, SOFT, 'left', 400, 12); text(money(most), ax, vy + 24, SOFT, 'left', 400, 12);
    for (const b of list) { const x = left(b), hb = Math.round(b.b * k), hs = Math.round(b.s * k); g.fillStyle = '#7a63ff'; g.fillRect(x, base - hb, body, hb); g.fillStyle = '#b9b6c6'; g.fillRect(x, base - hb - hs, body, hs); }
  }
  /* buyers minus sellers, added up over the visible candles */
  if (sumH) {
    let sum = 0; const line = list.map((b) => (sum += b.b - b.s)), hi = Math.max(0, ...line), lo = Math.min(0, ...line), C = (x) => cy + 26 + (hi - x) / (hi - lo || 1) * (sumH - 34);
    g.fillStyle = LINE; g.fillRect(0, cy, W, 1);
    text(wide ? 'Buyers minus sellers, added up: ' + money(Math.abs(sum)) + ' more ' + (sum < 0 ? 'sold than bought' : 'bought than sold') + ' in these ' + span(list.length * tf) : money(Math.abs(sum)) + ' more ' + (sum < 0 ? 'sold' : 'bought'), 0, cy + 12, SOFT, 'left', 400, 12);
    const at = (i) => X(list[i].t) + bw / 2, points = line.map((x, i) => [at(i), C(x)]);
    g.beginPath(); g.moveTo(at(0), C(0)); for (const [x, y] of points) g.lineTo(x, y); g.lineTo(at(list.length - 1), C(0)); g.closePath(); g.fillStyle = sum < 0 ? '#2b2832' : '#1d1740'; g.fill();
    path('#6a647d', 1, [], [[0, C(0)], [cw, C(0)]]); path(sum < 0 ? SELL : BUY, 1.5, [], points);
  }
  const clock = (t) => tf < 6e4 && gap < 6e4 ? hms(t) : new Date(t).getHours() + new Date(t).getMinutes() ? hms(t, false) : new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  for (const t of times) if (!m || Math.abs(X(t) - mx) > 60) text(clock(t), X(t), H - timeH / 2, SOFT, 'center');
  if (m) {
    path('#8d889f', 1, [3, 4], [[mx, top], [mx, H - timeH]]);
    if (my !== null) { path('#8d889f', 1, [3, 4], [[0, my], [cw, my]]); tag(px(s.price(my)), ax - 4, my, axisW, '#2f2b3b', '#fff'); }
    const words = hms(ui.tool === 'look' && m.x < until ? b.t : s.time(m.x), tf < 6e4); font(600, 13); const w = g.measureText(words).width + 10; tag(words, Math.max(0, Math.min(cw - w, mx - w / 2)), H - timeH / 2, w, '#2f2b3b', '#fff');
  }

  const move = (b.c / b.o - 1) * 100, i = bars.indexOf(b);
  set('ohlc', (m ? [hms(b.t, tf < 6e4)] : []).concat('Open ' + px(b.o), 'High ' + px(b.h), 'Low ' + px(b.l), 'Close ' + px(b.c), (move < 0 ? '−' : '+') + Math.abs(move).toFixed(2) + '%', 'Buyers ' + money(b.b), 'Sellers ' + money(b.s)).join('   '));
  for (const [n] of AVERAGES) { const e = averages.find((a) => a[0] === n)?.[2][i]; set('ema' + n, e ? 'EMA ' + n + '  ' + px(e) : ''); }
}

/* ---------- numbers and trades ---------- */
/* Without a connection these say nothing: an old price must never look like a live one. */
function side() {
  const on = ui.state === 'live', put = (id, ok, s) => set(id, on && ok ? s() : '–'), now = M.now();
  /* Nothing here runs often enough in a tab in the background, so its title shows no price. */
  put('last', M.last, () => px(M.last)); document.title = (document.hidden ? ui.coin : on ? px(M.last) + ' ' + ui.coin : ui.coin + ', ' + $('status').textContent.toLowerCase()) + ', Valain';
  put('chg', M.chg !== null, () => (M.chg < 0 ? '−' : '+') + Math.abs(M.chg).toFixed(2) + '%'); $('chg').className = M.chg >= 0 ? 'buy' : '';
  put('fund', M.fund !== null, () => (M.fund < 0 ? '−' : '') + Math.abs(M.fund * 100).toFixed(4) + '%');
  const s = Math.max(0, M.next - now) / 1000; set('fundcap', on && M.next ? 'Funding in ' + Math.floor(s / 3600) + 'h ' + String(Math.floor(s / 60) % 60).padStart(2, '0') + 'm' : 'Funding');
  put('vol', M.vol, () => money(M.vol));
  const [b, l] = lastMinute(M.s5, now), waits = near(M), [x, y] = waits || [0, 0];
  put('mb', true, () => 'Buyers ' + money(b)); put('ms', true, () => 'Sellers ' + money(l)); $('mbi').style.width = (b + l ? b / (b + l) * 100 : 50) + '%';
  put('wb', waits, () => 'To buy ' + money(x)); put('ws', waits, () => 'To sell ' + money(y)); $('wbi').style.width = (x + y ? x / (x + y) * 100 : 50) + '%';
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
/* What is saved with it is what the page shows at that moment, not a price that came in since. */
let saving = false, shown = null;
const fields = FIELDS.map(([name]) => $(name)), boxes = all('#data input');
function idea() {
  const typed = Object.fromEntries(fields.map((e) => [e.id, e.value])), data = boxes.filter((e) => e.checked).map((e) => e.value);
  const can = badge(ui.coin, data), text = reason(ui.coin, typed, data), now = along(ui.state, ui.coin, M.last, ui.tf);
  shown = now && { ...now, reason: text };
  $('badge').dataset.can = can.state; set('sign', can.sign); set('can', can.name + '.'); set('because', can.why);
  set('left', room(left(text))); $('left').classList.toggle('warn', left(text) < 0);
  set('with', shown ? 'Saved with it: ' + shown.coin + ' at ' + px(shown.price) + ', ' + day(Date.now()) + ', ' + hms(Date.now(), false) : '');
  set('missing', missing(!!shown, typed, data, left(text)));
  $('writing').disabled = saving; $('save').disabled = !!$('missing').textContent;
}
$('writing').oninput = idea;
$('save').onclick = async () => {
  const sent = shown, words = shown.coin + ' at ' + px(shown.price); saving = true; set('notsaved', ''); idea();
  let j; try { j = await (await fetch('/api/ideas', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(sent) })).json(); } catch { j = { error: 'Not saved: the Valain app doesn’t answer. Is its window still open?' }; }
  saving = false; $('writing').disabled = false;
  if (j.error) { set('notsaved', j.error); $('save').focus(); }
  else {
    set('savedas', 'Saved as idea ' + j.number); set('savedat', words + ', ' + day(Date.parse(j.time)) + ', ' + hms(Date.parse(j.time), false));
    for (const e of fields) e.value = ''; for (const e of boxes) e.checked = false; $('writing').hidden = true; $('saved').hidden = false; $('savedas').focus(); look();
  }
  idea();
};
$('another').onclick = () => { $('saved').hidden = true; $('writing').hidden = false; fields[0].focus(); };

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
for (const e of all('[data-layer]')) e.onclick = () => { ui.off[e.dataset.layer] = !ui.off[e.dataset.layer]; store.set('off', JSON.stringify(ui.off)); controls(); };
for (const e of all('[data-panel]')) e.onclick = () => { ui.shut[e.dataset.panel] = !ui.shut[e.dataset.panel]; store.set('shut', JSON.stringify(ui.shut)); controls(); side(); };
$('undo').onclick = () => { ui.draw[ui.coin + ui.tf] = mine().slice(0, -1); ui.ruler = null; soon(); };
$('wipe').onclick = () => { ui.draw[ui.coin + ui.tf] = []; ui.ruler = null; soon(); };
$('hide').onclick = () => { ui.hidden = !ui.hidden; controls(); };

/* A point of the chart as time and price, kept inside the candles */
const point = (e) => { const o = ui.geo; return [o.time(Math.max(0, Math.min(o.cw, e.offsetX))), o.price(Math.max(o.top, Math.min(o.top + o.ph, e.offsetY)))]; };
let from = null, drag = null;
const newest = () => M[ui.tf].at(-1).t;
const go = (t) => { ui.end = t === null ? null : stop(M[ui.tf], ui.n, t); soon(); };
$('back').onclick = () => { go(null); cv.focus(); };
cv.onpointerdown = (e) => {
  if (!ui.geo || e.button || e.offsetX > ui.geo.cw || ui.tool !== 'look' && e.offsetY > ui.geo.top + ui.geo.ph) return;
  try { cv.setPointerCapture(e.pointerId); } catch {}
  if (ui.tool === 'look') { drag = { x: e.offsetX, end: ui.end ?? newest() }; cv.classList.add('drags'); return; }
  const a = point(e); from = [e.offsetX, e.offsetY]; ui.tmp = { k: ui.tool, a, b: a }; ui.ruler = null; ui.hidden = false; controls();
};
cv.onpointermove = (e) => { if (drag && ui.geo) go(drag.end - (e.offsetX - drag.x) / ui.geo.bw * TFS[ui.tf][1]); ui.mouse = { x: e.offsetX, y: e.offsetY }; if (ui.tmp && ui.geo) ui.tmp.b = point(e); soon(); };
const drop = () => { drag = null; cv.classList.remove('drags'); };
cv.onpointerup = (e) => {
  drop();
  const t = ui.tmp; if (!t) return; ui.tmp = null;
  const real = t.k === 'level' || Math.abs(e.offsetX - from[0]) + Math.abs(e.offsetY - from[1]) > 6;
  if (real && t.k === 'measure') ui.ruler = t; else if (real) ui.draw[ui.coin + ui.tf] = mine().concat([t]);
  soon();
};
cv.onpointercancel = () => { drop(); ui.tmp = null; ui.mouse = null; soon(); };
cv.onpointerleave = () => { if (!ui.tmp) { ui.mouse = null; soon(); } };
/* While it follows the market the newest candle stays where it is, otherwise the time under the mouse. */
const zoom = (more, x) => {
  const o = ui.geo; if (!o) return; const tf = TFS[ui.tf][1], n = Math.round(Math.max(30, Math.min(500, ui.n * (more ? 1.12 : 0.89))));
  const end = ui.end === null ? null : o.time(x) - x / (o.cw / (n + AHEAD)) * tf + (n - 1) * tf; ui.n = n; go(end);
};
cv.addEventListener('wheel', (e) => {
  if (!ui.geo || drag) return; e.preventDefault();
  if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) go((ui.end ?? newest()) + Math.sign(e.deltaX) * Math.ceil(ui.n / 40) * TFS[ui.tf][1]); else if (e.deltaY) zoom(e.deltaY > 0, Math.min(e.offsetX, ui.geo.cw));
}, { passive: false });
cv.ondblclick = () => { if (ui.tool === 'look') go(null); };
cv.onkeydown = (e) => {
  if (!ui.geo || e.ctrlKey || e.metaKey || e.altKey) return; const by = Math.ceil(ui.n / 10) * TFS[ui.tf][1];
  const act = { '+': () => zoom(false, ui.geo.cw / 2), '-': () => zoom(true, ui.geo.cw / 2), ArrowLeft: () => go((ui.end ?? newest()) - by), ArrowRight: () => go((ui.end ?? newest()) + by), End: () => go(null) }[e.key];
  if (act) { e.preventDefault(); act(); }
};
/* Back from another tab, or the PC has slept: is it still live? */
document.addEventListener('visibilitychange', () => { if (!document.hidden) live.feed.check(); side(); });
addEventListener('resize', () => { soon(); side(); });

/* What a button of the Market briefing hands over (P10.30): read once. Anything else that may stand there does nothing. */
function handed() {
  try {
    const text = sessionStorage.getItem('valain-from'); sessionStorage.removeItem('valain-from'); const { coin, saw, data } = JSON.parse(text), is = (list, name) => Object.keys(list).includes(name);
    return is(COINS, coin) && typeof saw === 'string' && Array.isArray(data) && data.every((d) => is(DATA, d)) ? { coin, saw, data } : null;
  } catch { return null; }
}
const given = handed();
if (given) { ui.coin = given.coin; ui.shut.idea = false; $('saw').value = given.saw; for (const e of boxes) e.checked = given.data.includes(e.value); }

let queued = false; function soon() { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; draw(); }); } }
start(ui.coin); controls(); if (given) fields.find((e) => !e.value)?.focus();
setInterval(() => { if (M.bookOk && M.base) M.sample(M.now()); }, 1000);
let n = 0; setInterval(() => { if (document.hidden || ui.state === 'none') return; soon(); if (++n % 2 === 0) side(); }, 125);
