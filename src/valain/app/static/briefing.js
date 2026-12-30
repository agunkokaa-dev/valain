/* The Market briefing (P10.30, P10.31): five questions about one coin. briefing.mjs works the answers out, feed.mjs brings the live market, and this puts both on the page. */
import { FRESH, H, STATES, WINDOW, crowd, end, from, hours, jump, least, mood, named, paidFrom, push, rates, signed, times, trend } from '/static/briefing.mjs';
import { COINS, LiveFeed, Market } from '/static/feed.mjs';
import { $, ask, button, clock, lines, make, pc, picture, say, show } from '/static/page.mjs';
import { some } from '/static/runs.mjs';
import { money } from '/static/scale.mjs';
import { badge, total } from '/static/words.mjs';

const OLD = H + 300e3, KEPT = 'valain-coin';   /* live.js keeps its coin under the same name */
/* The two questions about past days. The server refuses them for hours before FRESH (D-036). */
const PAST = {
  bars: { url: (s, t) => '/binance/fapi/v1/klines?symbol=' + s + '&interval=1h&startTime=' + from(t) + '&limit=1500', read: hours, what: 'the prices of the last weeks' },
  paid: { url: (s, t) => '/binance/fapi/v1/fundingRate?symbol=' + s + '&startTime=' + paidFrom(t) + '&limit=1000', read: rates, what: 'the payments of the last weeks' },
};
const got = Object.fromEntries(['trend', 'mood', 'crowd', 'push', 'jump'].map((k) => [k, { none: '' }]));   /* the answers */
/* past: what PAST brought, each with the full hour it is about. c: the hour of the page. pointed: the place under the mouse, chosen: that of the slider */
let M, feed, coin, state, since, past, c, ring, pointed = null, chosen = WINDOW;

const full = (t) => Math.floor(t / H) * H, held = (v) => Math.min(1, Math.max(0, v)), hm = (t) => clock(t).slice(-5);

/* ---------- the pictures ---------- */
const ends = (k, ...words) => $('ends-' + k).replaceChildren(...words.map((w) => make('span', '', w)));
/* One line around 0. Its scale is the smallest of these that holds all of it, so it doesn't zoom by itself. */
function lane(id, label, list, scales, digits, zero, behind = () => []) {
  const most = Math.max(...list.map(Math.abs)), top = scales.find((s) => s >= most) ?? scales.at(-1), y = (v) => (held(.5 - v / top / 2) * 1000).toFixed(1), name = make('span', 'inside', zero); let on = false; name.style.top = '50%';
  const d = list.map((v, i) => { const to = v === null ? '' : (on ? 'L' : 'M') + (i / (list.length - 1) * 1000).toFixed(1) + ' ' + y(v); on = v !== null; return to; }).join('');
  $(id).replaceChildren(...lines([{ at: 0, text: signed(top, digits) }, { at: .5, text: '0%', zero: true }, { at: 1, text: signed(-top, digits) }]), name, picture(label, [...behind(y), ['told', d]]));
}
/* On the map: from a third to three times normal, each doubling as long as the next. What is outside stands at the edge. */
const spot = ({ moves, trading }) => ({ left: held(.5 + Math.log(trading) / Math.log(3) / 2), top: held(.5 - Math.log(moves) / Math.log(3) / 2) }), put = (e, { left, top }) => { e.style.left = pc(left); e.style.top = pc(top); return e; };
const between = (list, digits) => 'between ' + signed(Math.min(...list), digits) + ' and ' + signed(Math.max(...list), digits);
const DRAW = {
  trend(a) {
    lane('pic-trend', 'The price over 28 days, against the price at their start: ' + between(a.line, 1) + ', and ' + signed(a.change, 1) + ' at the end.', a.line, [.1, .2, .5, 1, 2, 5], 0, 'The price 28 days ago'); ends('trend', clock(c - WINDOW * H), clock(c));
  },
  mood(a) {
    const corners = STATES.map((name, i) => { const e = make('span', name === a.name ? 'corner on' : 'corner', name); e.style.left = i % 2 ? '50%' : '0'; e.style.top = i < 2 ? '50%' : '0'; e.style.placeItems = (i < 2 ? 'end ' : 'start ') + (i % 2 ? 'end' : 'start'); return e; });
    const trail = a.line.slice(-25).filter(Boolean).map(spot).map(({ left, top }, i) => (i ? 'L' : 'M') + (left * 1000).toFixed(1) + ' ' + (top * 1000).toFixed(1)).join(''); ring = make('b', 'picked');
    $('pic-mood').replaceChildren(...corners, ...lines([{ at: 0, text: 'moves 3×' }, { at: .5, text: 'normal' }, { at: 1, text: 'moves 1/3' }]), picture('A map with four corners, from quiet to busy and from calm to wild. The market is ' + a.name.toLowerCase() + ': moves ' + times(a.moves) + ' and trading ' + times(a.trading) + ' times normal. The line is its way in the last 24 hours.', [['normal', 'M0 500H1000M500 0V1000'], ['trail', trail]]), ring, put(make('b'), spot(a)));
    ends('mood', 'trading 1/3', 'normal', 'trading 3×');
  },
  crowd(a) {
    const known = a.line.filter((v) => v !== null), { low, mid, high } = a.usual;
    lane('pic-crowd', 'What longs pay shorts, over 28 days, as the average of 24 hours: ' + between(known, 4) + ', and ' + signed(a.rate, 4) + ' at the end. Half of the time it was between ' + signed(low, 4) + ' and ' + signed(high, 4) + '.', a.line, [.0002, .0005, .001, .002, .005, .01, .02, .05], 2, 'Nobody pays', (y) => [['band', 'M0 ' + y(high) + 'H1000V' + y(low) + 'H0Z'], ['mid', 'M0 ' + y(mid) + 'H1000']]); ends('crowd', clock(c - WINDOW * H), clock(c));
  },
  push(a) {
    const moves = a.line.map((p) => p.move), sums = a.line.map((p) => p.sum);
    lane('pic-push', 'The price over 24 hours, against the price at their start: ' + between(moves, 2) + ', and ' + signed(moves.at(-1), 2) + ' at the end.', moves, [.02, .05, .1, .2, .5, 1], 0, 'The price 24 hours ago');
    lane('pic-sum', 'What was bought minus what was sold, added up over the same 24 hours, as a share of all that was traded: ' + between(sums, 1) + ', and ' + signed(sums.at(-1), 1) + ' at the end.', sums, [.05, .1, .2, .5, 1], 0, 'As much bought as sold'); ends('push', clock(a.line[0].t), clock(a.line.at(-1).t));
  },
  /* From the farthest step above the price down to the farthest below. The length of the bars has a fixed scale too: 2, 5 or 10 and zeros. */
  jump(a) {
    const steps = [...a.above.toReversed(), ...a.below], most = Math.max(...steps, 1), top = [.2, .5, 1].map((f) => f * 10 ** Math.ceil(Math.log10(most))).find((s) => s >= most) ?? most, out = a.out && (a.out.side === 'above' ? 9 - a.out.k : 10 + a.out.k), x = (v) => (v / top * 1000).toFixed(1);
    const bars = (those) => steps.map((v, i) => those(i) ? 'M0 ' + (i * 50 + 6) + 'H' + x(v) + 'V' + (i * 50 + 44) + 'H0Z' : '').join('');
    $('pic-jump').replaceChildren(...lines([{ at: 0, text: signed(10 * a.step, 1) }, { at: .5, text: 'the price', zero: true }, { at: 1, text: signed(-10 * a.step, 1) }]), picture('Waiting orders in ten steps above and ten below the price. ' + a.say + ' ' + a.more, [['waits', bars((i) => i !== out)], ['largest', bars((i) => i === out)], ['mid', 'M' + x(a.usual) + ' 0V1000']]));
    ends('jump', '$0', money(top)); say('read-jump', (a.out ? 'Violet: the step that stands out. ' : '') + 'Dashed: a usual step, ' + money(a.usual) + '.');
  },
};

/* ---------- the answers ---------- */
/* a: an answer of briefing.mjs, or why there is none. bad: because something is wrong with the page or the data */
function row(k, a) {
  got[k] = a; const can = a.none === undefined && badge(coin, a.data), off = !can ? 'An idea needs an answer first.' : can.state !== 'today' ? can.name + '. ' + can.why : a.rule ? '' : 'Nothing is different here, so there is no rule to try.';
  say('say-' + k, a.none ?? a.say); $('say-' + k).className = 'word' + (can ? '' : a.bad ? ' no bad' : a.wait ? ' no wait' : ' no'); say('more-' + k, can ? [a.text, a.more].filter(Boolean).join(' ') : ''); say('off-' + k, off); $('use-' + k).disabled = off !== '';
  if (can) DRAW[k](a); else { for (const id of ['pic-' + k, 'ends-' + k, ...(k === 'push' ? ['pic-sum'] : [])]) $(id).replaceChildren(); say('read-' + k, ''); }
}
/* Questions 1 to 3. An answer that is too old is none: it would look like now. */
function weeks() {
  const t = M.now(), { bars, paid } = past, why = (s) => !s.rows || s.c > t ? { none: s.why, bad: s.bad, wait: true } : t - s.c > OLD ? { none: 'The newest full hour the page has ended ' + clock(s.c) + '. That is too old to say how it is now. It asks Binance again.', bad: true } : null;
  c = [bars, paid].find((s) => !why(s))?.c ?? full(t);
  row('trend', why(bars) ?? trend(bars.rows, t)); row('mood', why(bars) ?? mood(bars.rows, t)); row('crowd', why(paid) ?? crowd(paid.rows, c)); hour();
}
/* Questions 4 and 5. Without a connection they say nothing: an old number must never look like a live one. */
function live() {
  const on = state === 'live', none = { none: state === 'wait' ? 'Connecting to Binance.' : 'There is no live data: Binance can’t be reached. The page tries again by itself.', bad: state === 'none', wait: true };
  row('push', on ? push(M.m5, M.now()) : none); row('jump', on ? jump(M) : none); hour();
  const kept = M.liqs.length < 1000 ? since : M.liqs[0].T;   /* the feed drops the oldest ones */
  const closed = (sell, name) => { const those = M.liqs.filter((e) => e.sell === sell); return some(those.length, name, name + 's') + (those.length ? ' for ' + money(those.reduce((s, e) => s + e.usd, 0)) : ''); };
  say('closes', on ? 'Forced closes seen since ' + clock(kept) + ': ' + closed(true, 'long') + ' and ' + closed(false, 'short') + '.' : '');
}
/* The same hour in every picture that has it. The right end of the slider is the last full hour. */
function hour() {
  const known = ['trend', 'mood', 'crowd'].some((k) => got[k].none === undefined), slider = $('hour');
  show('hours', known || got.push.none === undefined); slider.min = known ? 0 : WINDOW - 23; slider.value = chosen; say('asof', known ? 'As of ' + hm(c) : '');   /* question 4 alone has 24 hours, and a browser moves the value with the ends */
  const at = pointed ?? Number(slider.value), t = c - (WINDOW - at) * H, i = got.push.line?.findIndex((p) => p.t === t) ?? -1; say('when', clock(t)); slider.setAttribute('aria-valuetext', clock(t));
  const told = {
    trend: ({ line }) => [at / WINDOW, 'the price was ' + signed(line[at], 1) + ' against the start of these 28 days.'],
    mood: ({ line }) => [null, line[at] ? named(line[at]).toLowerCase() + ', with moves ' + times(line[at].moves) + ' and trading ' + times(line[at].trading) + ' times normal.' : 'not known.'],
    crowd: ({ line, every }) => [at / WINDOW, line[at] === null ? 'not known.' : !line[at] ? 'neither side paid the other.' : (line[at] > 0 ? 'longs paid shorts ' : 'shorts paid longs ') + least(line[at]) + ' every ' + some(every, 'hour', 'hours') + '.'],
    push: ({ line }) => i < 0 ? [null, 'not in these 24 hours.'] : [i / (line.length - 1), 'the price was ' + signed(line[i].move, 2) + ' against the start of these 24 hours, and buyers minus sellers ' + signed(line[i].sum, 1) + ' of all that was traded.'],
  };
  for (const [k, words] of Object.entries(told)) {
    const [x, said] = got[k].none === undefined ? words(got[k]) : [null, '']; say('read-' + k, said && clock(t) + ': ' + said);
    if (k !== 'mood') { $('cross-' + k).hidden = x === null; $('cross-' + k).style.left = pc(x ?? 0); }
  }
  const then = got.mood.line?.[at]; if (ring) { ring.hidden = !then || at === WINDOW; if (then) put(ring, spot(then)); }
}

/* ---------- the data ---------- */
/* s belongs to the coin that was asked for. If another one is chosen meanwhile, nobody looks at it any more. */
async function load(k) {
  const s = past[k], t = M.now(), off = s.off = skew(); s.next = t + 60e3;
  const j = await ask(PAST[k].url(coin + 'USDT', t)); if (s.off !== off) return;   /* the clock was wrong, and it has asked again */
  if (!Array.isArray(j)) Object.assign(s, { rows: null, bad: true, next: M.now() + 60e3, why: (j.lost ? j.error : 'Binance didn’t send ' + PAST[k].what + '.') + ' The page asks again in a minute.' });
  else { const rows = PAST[k].read(j); s.c = k === 'bars' && rows.length ? end(rows) : full(t); s.rows = rows; if (s.c === full(t)) s.next = s.c + H + 20e3; }   /* a new hour needs some seconds until it is there */
  weeks();
}
/* Before FRESH there is nothing to ask for, and briefing.mjs says why. What was asked for before the feed corrected the clock of this PC can be about a wrong hour. */
const skew = () => M.now() - Date.now();
function tick() {
  const t = M.now(); for (const [k, s] of Object.entries(past)) if (t < FRESH) Object.assign(s, { rows: [], c: full(t) }); else if (t >= s.next || Math.abs(skew() - s.off) > 60e3) load(k);
  weeks();
}
function status(s) {
  state = s; document.body.dataset.state = s; say('status', { wait: 'Connecting', live: 'Live', none: 'No live data' }[s]);
  if (s === 'live') { since ??= M.now(); tick(); } live();
}
function start(k) {
  feed?.stop(); coin = k; try { localStorage.setItem(KEPT, k); } catch {}
  const mine = M = new Market(k); since = null; past = Object.fromEntries(Object.keys(PAST).map((name) => [name, { rows: null, c: 0, next: 0, why: 'Asking Binance for the last weeks.', bad: false }]));
  for (const b of $('coins').children) b.setAttribute('aria-pressed', String(b.textContent === k));
  tick(); status('wait'); feed = new LiveFeed(M, (s) => { if (mine === M) status(s); });
}

/* ---------- controls ---------- */
for (const k of Object.keys(got)) $('use-' + k).onclick = () => { sessionStorage.setItem('valain-from', JSON.stringify({ coin, saw: new Date(c).toISOString().slice(0, 16).replace('T', ' ') + ' UTC, ' + got[k].saw(coin), data: got[k].data })); location.href = '/live'; };
$('hour').oninput = () => { chosen = Number($('hour').value); hour(); };
for (const k of ['trend', 'crowd', 'push']) {
  const over = $('over-' + k);
  over.onpointermove = over.onpointerdown = (e) => {
    if (got[k].none !== undefined) return; const b = over.getBoundingClientRect(), x = held((e.clientX - b.x) / b.width); pointed = Math.round(x * WINDOW);
    if (k === 'push') { const { line } = got.push, t = line[Math.round(x * (line.length - 1))].t, near = line.map((p) => p.t).filter((p) => p % H === 0 && p <= c).reduce((p, q) => Math.abs(q - t) < Math.abs(p - t) ? q : p, c); pointed = WINDOW - (c - near) / H; }
    hour();
  };
  over.onpointerleave = over.onpointercancel = () => { pointed = null; hour(); };
}
$('coins').append(...Object.keys(COINS).map((k) => button('', k, () => { if (k !== coin) start(k); })));
/* Back from another tab, or the PC has slept: is it still live, and is there a new hour? */
document.addEventListener('visibilitychange', () => { if (!document.hidden) { feed.check(); tick(); live(); } });
setInterval(tick, 30e3); setInterval(() => { if (state === 'live' && !document.hidden) live(); }, 5000);

let first = null; try { first = localStorage.getItem(KEPT); } catch {}
start(Object.keys(COINS).includes(first) ? first : 'BTC');
const j = await ask('/api/ideas'); say('total', j.error ?? total(j) + ' Each test of an idea adds at least one try.'); if (j.error) $('total').className = 'warn';
