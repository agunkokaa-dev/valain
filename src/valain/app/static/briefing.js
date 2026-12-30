/* The Market briefing (P10.30, P10.31, P10.34): five questions about one coin. briefing.mjs works the answers out, feed.mjs brings the live market, and this puts both on the page: the three about weeks on one time line, the two about today on another. */
import { EARLY, FRESH, H, STATES, WINDOW, crowd, end, from, hours, jump, least, mood, named, opens, paidFrom, push, rates, signed, times, trend } from '/static/briefing.mjs';
import { COINS, LiveFeed, Market } from '/static/feed.mjs';
import { move, still } from '/static/motion.mjs';
import { $, ask, button, clock, lines, make, pc, picture, say, show } from '/static/page.mjs';
import { some } from '/static/runs.mjs';
import { digits, money } from '/static/scale.mjs';
import { city } from '/static/towers.mjs';
import { badge, total } from '/static/words.mjs';

const OLD = H + 300e3, KEPT = 'valain-coin', VIEW = 'valain-day';   /* live.js keeps its coin under the same name */
const DAY = [.02, .03, .05, .1, .2, .5, 1];   /* the scales of a day's price */
const LAST = 23, FIRST = WINDOW - LAST;   /* the 24 hours of question 4 are the last 24 places of the 28 days */
const NOW = .88, TALL = .31, PUSH = .17, GAP = .02;   /* in the picture of question 4: where now is, and how much of its height the price and a push may take to each side */
/* The two questions about past days. The server refuses them for hours before FRESH (D-036). */
const PAST = {
  bars: { url: (s, t) => '/binance/fapi/v1/klines?symbol=' + s + '&interval=1h&startTime=' + from(t) + '&limit=1500', read: hours, what: 'the prices of the last weeks' },
  paid: { url: (s, t) => '/binance/fapi/v1/fundingRate?symbol=' + s + '&startTime=' + paidFrom(t) + '&limit=1000', read: rates, what: 'the payments of the last weeks' },
};
const WEEKS = ['trend', 'mood', 'crowd'], got = Object.fromEntries([...WEEKS, 'push', 'jump'].map((k) => [k, { none: '' }]));   /* the answers */
/* past: what PAST brought, each with the full hour it is about. c: the hour of the page. pointed: the place under the mouse, chosen: that of the sliders. step: the step of waiting orders under the mouse. film: what is being played. shown: the questions whose picture has been drawn once, so that it moves only the first time. told: the time of the newest trade. */
let M, feed, coin, state, since, past, c, ring, pointed = null, chosen = WINDOW, step = null, film = null, shown = new Set(), told = 0;

const full = (t) => Math.floor(t / H) * H, held = (v, low = 0, high = 1) => Math.min(high, Math.max(low, v)), hm = (t) => clock(t).slice(-5), side = (v) => v < 0 ? 'sold' : 'bought';
const put = (e, { left, top, width, height }) => { for (const [k, v] of Object.entries({ left, top, width, height })) if (v !== undefined) e.style[k] = pc(v); return e; };
const fits = (list, scales) => { const most = Math.max(...list.map(Math.abs)); return scales.find((s) => s >= most) ?? scales.at(-1); };   /* the smallest scale that holds all of it, so it doesn't zoom by itself */
const path = (list, x, y) => { let on = false; return list.map((v, i) => { const d = v === null ? '' : (on ? 'L' : 'M') + (x(i) * 1000).toFixed(1) + ' ' + (y(v) * 1000).toFixed(1); on = v !== null; return d; }).join(''); };
const along = (i) => i / WINDOW, between = (list, n) => 'between ' + signed(Math.min(...list), n) + ' and ' + signed(Math.max(...list), n);
const drawn = (k, fresh) => { $('pic-' + k).className = fresh ? 'plot fresh' : 'plot'; };   /* its line draws itself (app.css) */
const name = (text, at) => put(make('span', 'inside', text), { top: at });

/* ---------- the pictures ---------- */
const ends = (k, ...words) => $('ends-' + k).replaceChildren(...words.map((w) => make('span', '', w)));
/* On the map: from a third to three times normal, each doubling as long as the next. What is outside stands at the edge. */
const spot = ({ moves, trading }) => ({ left: held(.5 + Math.log(trading) / Math.log(3) / 2), top: held(.5 - Math.log(moves) / Math.log(3) / 2) });
const height = (top) => (v) => held(.5 - v / top / 2);
const DRAW = {
  trend(a, fresh) {
    const top = fits(a.line, [.1, .2, .5, 1, 2, 5]), y = height(top), area = (keep) => path(a.line.map(keep), along, y) + 'L1000 500L0 500Z';
    drawn('trend', fresh); $('pic-trend').replaceChildren(...lines([{ at: 0, text: signed(top, 0) }, { at: .5, text: '0%', zero: true }, { at: 1, text: signed(-top, 0) }]), name('The price 28 days ago', .5),
      picture(a.say + ' The price over 28 days, against the price at their start: ' + between(a.line, 1) + ', and ' + signed(a.change, 1) + ' at the end.', [['over', area((v) => Math.max(v, 0))], ['under', area((v) => Math.min(v, 0))], ['told', path(a.line, along, y)]]), put(make('b', 'end'), { left: 1, top: y(a.change) }));
    ends('trend', clock(c - WINDOW * H), clock(c));
  },
  mood(a) {
    const corners = STATES.map((text, i) => { const e = put(make('span', text === a.name ? 'corner on' : 'corner', text), { left: i % 2 / 2, top: i < 2 ? .5 : 0 }); e.style.placeItems = (i < 2 ? 'end ' : 'start ') + (i % 2 ? 'end' : 'start'); return e; });
    const spots = a.line.map((h) => h && spot(h)), at = ({ left, top }) => (left * 1000).toFixed(1) + ' ' + (top * 1000).toFixed(1); ring = make('b', 'picked');
    $('pic-mood').replaceChildren(...corners, ...lines([{ at: 0, text: 'moves 3×' }, { at: .5, text: 'normal' }, { at: 1, text: 'moves 1/3' }]), picture(a.say + ' A map with four corners, from quiet to busy and from calm to wild: moves ' + times(a.moves) + ' and trading ' + times(a.trading) + ' times normal. The dots are the hours of the last 28 days, the line is its way in the last 24 hours.',
      [['cloud', spots.filter(Boolean).map((s) => 'M' + at(s) + 'h.01').join('')], ['normal', 'M0 500H1000M500 0V1000'], ['trail', spots.slice(-25).filter(Boolean).map((s, i) => (i ? 'L' : 'M') + at(s)).join('')]]), ring, put(make('b', 'here'), spot(a)));
    ends('mood', 'trading 1/3', 'normal', 'trading 3×');
  },
  /* The dots are the 27 days before, each at the hour that is compared with now. Filled: this side paid less than now. */
  crowd(a, fresh) {
    const known = a.line.filter((v) => v !== null), { low, mid, high } = a.usual, top = fits(known, [.0002, .0005, .001, .002, .005, .01, .02, .05]), y = height(top), days = Array.from({ length: 27 }, (_, k) => WINDOW - 24 * (k + 1)), less = (i) => Math.sign(a.rate) * (a.rate - a.line[i]) > 1e-12, dots = (cls, which) => [cls, days.filter(which).map((i) => 'M' + (along(i) * 1000).toFixed(1) + ' ' + (y(a.line[i]) * 1000).toFixed(1) + 'h.01').join('')], level = (v) => (y(v) * 1000).toFixed(1);
    drawn('crowd', fresh); $('pic-crowd').replaceChildren(...lines([{ at: 0, text: signed(top, 2) }, { at: .5, text: '0%', zero: true }, { at: 1, text: signed(-top, 2) }]), name('Longs pay', .1), name('Shorts pay', 1), picture(a.say + ' What longs pay shorts, over 28 days, as the average of 24 hours: ' + between(known, 4) + ', and ' + signed(a.rate, 4) + ' at the end. Half of the time it was between ' + signed(low, 4) + ' and ' + signed(high, 4) + '.',
      [['band', 'M0 ' + level(high) + 'H1000V' + level(low) + 'H0Z'], ['mid', 'M0 ' + level(mid) + 'H1000'], ['told', path(a.line, along, y)], ['level', 'M0 ' + level(a.rate) + 'H1000'], dots('day', () => true), dots('less', less)]), put(make('b', 'end'), { left: 1, top: y(a.rate) }));
    ends('crowd', clock(c - WINDOW * H), clock(c));
  },
  /* The price, and for each hour who pushed it: buyers from below, sellers from above. The longer the push, the larger their part of the trading. */
  push(a, fresh) {
    const moves = a.line.map((p) => p.move), top = fits(moves, DAY), strong = fits(a.blocks.map((b) => b.net), [.1, .2, .5, 1]), y = (v) => .5 - held(v / top, -1, 1) * TALL, x = (i) => (i + 1) / 288 * NOW, tip = y(moves.at(-1));
    const bars = a.blocks.map((b, k) => {
      const ys = moves.slice(k * 12, k * 12 + 12).map(y), long = Math.abs(b.net) / strong * PUSH, up = b.net >= 0, e = put(make('i', 'push ' + side(b.net)), { left: (k + .14) / 24 * NOW, width: .72 / 24 * NOW, top: up ? Math.max(...ys) + GAP : Math.min(...ys) - GAP - long, height: long });
      if (fresh) move(e, [{ transform: up ? 'translateY(60%)' : 'translateY(-60%)', opacity: 0 }, { transform: 'none', opacity: 1 }], 420, 300 + k * 26); return e;
    });
    drawn('push', fresh); $('pic-push').replaceChildren(put(make('i', 'column'), { width: NOW / 24 }), ...lines([{ at: y(top), text: signed(top, 0) }, { at: .5, text: '0%', zero: true }, { at: y(-top), text: signed(-top, 0) }]), ...bars,
      picture(a.say + ' The price over 24 hours, against the price at their start: ' + between(moves, 2) + ', and ' + signed(moves.at(-1), 2) + ' at the end. For each hour, how much more was bought or sold: ' + between(a.blocks.map((b) => b.net), 0) + ' of what was traded, and ' + signed(a.net, 0) + ' in the last one.', [['told', path(moves, x, y)]]),
      put(make('span', 'when', clock(a.line[0].t).replace(/ \d{4}/, '')), { left: 0 }), put(make('span', 'when last', 'now'), { left: NOW }), put(make('b', 'now'), { left: NOW, top: tip }));
    /* The same price, much closer: from here the picture opens to the steps of question 5 */
    $('fan').replaceChildren(picture('', [['wedge', 'M0 ' + (tip * 1000).toFixed(1) + 'L1000 0V1000Z']])); $('trades').style.setProperty('--now', pc(tip));
    $('tug').replaceChildren(make('div', 'vals', make('span', '', money(a.bought) + ' bought'), make('span', '', money(a.sold) + ' sold')), make('div', 'rope', put(make('i', 'bought'), { width: a.bought / (a.bought + a.sold || 1) }), make('i', 'sold'), make('b', '')));
    if (solid) day.show(a.line, [['last hour', 1 - .5 / 24], ['6 hours ago', 18 / 24], ['12 hours ago', .5], ['24 hours ago', .5 / 24]], fresh);
  },
  /* Ten steps above the price and ten below it, the farthest outside. The length of the bars has a fixed scale too: 2, 5 or 10 and zeros. */
  jump(a, fresh) {
    const most = Math.max(...a.above, ...a.below, 1), top = [.2, .5, 1].map((f) => f * 10 ** Math.ceil(Math.log10(most))).find((s) => s >= most) ?? most, out = a.out && (a.out.side === 'above' ? 9 - a.out.k : 10 + a.out.k);
    const bars = steps(a).map(({ usd, up }, i) => { const e = put(make('i', 'wall ' + (up ? 'sold' : 'bought') + (i === out ? ' most' : '')), { top: wall(i), width: usd / top }); if (fresh) move(e, [{ width: 0 }, { width: e.style.width }], 520, 700 + Math.abs(i - 9.5) * 34); return e; });
    const label = out === null ? [] : [put(make('span', most / top > .55 ? 'much within' : 'much', money(most) + (a.usual ? ', ' + Number((most / a.usual).toFixed(most / a.usual < 10 ? 1 : 0)) + ' times a usual step' : '')), most / top > .55 ? { top: wall(out), width: most / top } : { top: wall(out), left: most / top })];
    $('pic-jump').replaceChildren(...lines([{ at: 0, text: signed(10 * a.step, 2) }, { at: .5, text: 'price', zero: true }, { at: 1, text: signed(-10 * a.step, 2) }]), ...bars, put(make('i', 'usual'), { left: a.usual / top }), ...label, make('b', 'now'), make('span', 'cost', M.last ? cost(M.last) : 'the price'), make('span', 'who up', 'Sell orders'), make('span', 'who', 'Buy orders'));
    $('pic-jump').setAttribute('role', 'img'); $('pic-jump').setAttribute('aria-label', 'Waiting orders in ten steps above and ten below the price. ' + a.say + ' ' + a.more + ' The up and down arrow keys go from step to step.'); ends('jump', '$0', money(top).replace('.00', '')); orders();
  },
};
const cost = (v) => v.toLocaleString('en-US', { minimumFractionDigits: digits(M.tick || 1), maximumFractionDigits: digits(M.tick || 1) });
/* From the farthest step above the price down to the farthest below, and where each stands: the price has the middle for itself */
const steps = (a) => [...a.above.map((usd, k) => ({ usd, k, up: true })).reverse(), ...a.below.map((usd, k) => ({ usd, k, up: false }))], wall = (i) => i * .046 + (i > 9 ? .08 : 0);
function orders() {
  const a = got.jump, one = a.none === undefined && step !== null ? steps(a)[step] : null, far = (k) => Number((k * a.step * 100).toFixed(2)) + '%', sum = (list) => money(list.reduce((s, v) => s + v, 0));
  $('pic-jump').querySelectorAll('.wall').forEach((e, i) => e.classList.toggle('on', one !== null && i === step));
  say('read-jump', a.none !== undefined ? '' : one ? far(one.k) + ' to ' + far(one.k + 1) + (one.up ? ' above' : ' below') + ': ' + money(one.usd) + ' of ' + (one.up ? 'sell' : 'buy') + ' orders wait.' : 'Within ' + far(10) + ' of the price wait ' + sum(a.above) + ' above and ' + sum(a.below) + ' below.');
}

/* ---------- the answers ---------- */
/* a: an answer of briefing.mjs, or why there is none. bad: because something is wrong with the page or the data */
function row(k, a) {
  got[k] = a; const can = a.none === undefined && badge(coin, a.data), use = $('use-' + k), off = !can ? 'An idea needs an answer first.' : can.state !== 'today' ? can.name + '. ' + can.why : a.rule ? '' : 'Nothing is different here, so there is no rule to try.';
  if (can && $('short-' + k).textContent !== a.short) move($('short-' + k), [{ opacity: 0, transform: 'translateY(10px)' }, { opacity: 1, transform: 'none' }], 360);
  $(k).className = 'ask' + (can ? '' : a.bad ? ' no bad' : a.wait ? ' no wait' : ' no'); say('short-' + k, can ? a.short : ''); say('say-' + k, a.none ?? (k === 'trend' ? a.more : a.text ?? a.say)); if ($('more-' + k)) say('more-' + k, can ? a.more : '');   /* what the big word has said isn't said again */
  if (use) { use.disabled = off !== ''; say('off-' + k, off); } else say('off-' + k, can ? 'No idea can be made from this yet: ' + (can.state === 'later' ? 'the test data doesn’t have it so far.' : 'there is no test data about it.') : '');
  if (can) { if (!(film && k === 'push')) { DRAW[k](a, !shown.has(k)); shown.add(k); } } else { for (const id of ['pic-' + k, ...(k === 'push' ? ['fan', 'tug'] : ['ends-' + k])]) $(id).replaceChildren(); say('read-' + k, ''); if (k === 'push') { cut(); day.clear(); } }
}
/* Questions 1 to 3. An answer that is too old is none: it would look like now. Before there can be any, one line says so for all three. */
function weeks() {
  const t = M.now(), { bars, paid } = past, why = (s) => !s.rows || s.c > t ? { none: s.why, bad: s.bad, wait: true } : t - s.c > OLD ? { none: 'The newest full hour the page has ended ' + clock(s.c) + '. That is too old to say how it is now. It asks Binance again.', bad: true } : null;
  c = [bars, paid].find((s) => !why(s))?.c ?? full(t);
  row('trend', why(bars) ?? trend(bars.rows, t)); row('mood', why(bars) ?? mood(bars.rows, t)); row('crowd', why(paid) ?? crowd(paid.rows, c));
  const early = WEEKS.every((k) => got[k].none === EARLY), { over, left } = opens(t); show('soon', early); show('weeks', !early);
  if (early) {
    say('soon-left', some(left, 'day', 'days')); say('soon-name', 'until three more answers, on 29 January 2027'); say('soon-why', 'They compare the coin with its last 28 days, and the days before 2027 are held back to test ideas.');
    if ($('soon-days').childElementCount !== 28 || $('soon-days').dataset.over !== String(over)) { $('soon-days').dataset.over = String(over); $('soon-days').replaceChildren(...Array.from({ length: 28 }, (_, i) => make('i', i < over ? 'on' : ''))); $('soon-days').setAttribute('aria-label', over + ' of 28 days are over'); }
  }
  hour();
}
/* Questions 4 and 5. Without a connection they say nothing: an old number must never look like a live one. */
function live() {
  const on = state === 'live', none = { none: state === 'wait' ? 'Connecting to Binance.' : 'There is no live data: Binance can’t be reached. The page tries again by itself.', bad: state === 'none', wait: true };
  row('push', on ? push(M.m5, M.now()) : none); row('jump', on ? jump(M) : none); hour(); ticker();
  const kept = M.liqs.length < 1000 ? since : M.liqs[0].T;   /* the feed drops the oldest ones */
  const closed = (sell, word) => { const those = M.liqs.filter((e) => e.sell === sell); return some(those.length, word, word + 's') + (those.length ? ' for ' + money(those.reduce((s, e) => s + e.usd, 0)) : ''); };
  say('closes', on ? 'Forced closes seen since ' + clock(kept) + ': ' + closed(true, 'long') + ' and ' + closed(false, 'short') + '.' : '');
}
/* The same hour in every picture that has it. The right end of a slider is the last full hour, or the last 60 minutes. */
function hour() {
  const known = WEEKS.some((k) => got[k].none === undefined), at = film?.at ?? pointed ?? chosen, t = c - (WINDOW - at) * H, k = at < FIRST ? LAST : at - FIRST; if (!film) { $('hour').value = chosen; $('block').value = Math.max(0, chosen - FIRST); if (chosen < FIRST) $('block').value = LAST; }
  show('hours', known); show('blocks', got.push.none === undefined); say('when', (at === WINDOW ? 'As of ' : '') + clock(t)); $('hour').setAttribute('aria-valuetext', clock(t));
  const words = {   /* about the hour that is chosen */
    trend: ({ line }) => 'the price was ' + signed(line[at], 1) + ' against the start of these 28 days.',
    mood: ({ line }) => line[at] ? named(line[at]).toLowerCase() + ', with moves ' + times(line[at].moves) + ' and trading ' + times(line[at].trading) + ' times normal.' : 'not known.',
    crowd: ({ line, every }) => line[at] === null ? 'not known.' : !line[at] ? 'neither side paid the other.' : (line[at] > 0 ? 'longs paid shorts ' : 'shorts paid longs ') + least(line[at]) + ' every ' + some(every, 'hour', 'hours') + '.',
  };
  const rest = {   /* as long as none is */
    trend: () => 'Point at an hour to read it in all three pictures.', mood: () => 'Grey: the hours of these 28 days. White: the way in the last 24.',
    crowd: ({ less, rate }) => rate ? 'Violet dots: the ' + less + ' of 27 days on which ' + (rate > 0 ? 'longs' : 'shorts') + ' paid less.' : '',
  };
  for (const q of WEEKS) {
    const on = got[q].none === undefined; say('read-' + q, !on ? '' : at === WINDOW ? rest[q](got[q]) : clock(t) + ': ' + words[q](got[q]));
    if (q !== 'mood') { $('cross-' + q).hidden = !on || at === WINDOW; $('cross-' + q).style.left = pc(along(at)); }
  }
  const then = got.mood.line?.[at]; if (ring) { ring.hidden = !then || at === WINDOW; if (then) put(ring, spot(then)); }
  if (got.push.none === undefined) {
    const b = got.push.blocks[k], text = hm(b.from) + ' to ' + hm(b.to); say('read-push', text + ': ' + money(b.bought) + ' bought, ' + money(b.sold) + ' sold, price ' + signed(b.move) + '.'); $('block').setAttribute('aria-valuetext', text);
    const parts = $('pic-push').querySelectorAll('.push'); parts.forEach((e, i) => e.classList.toggle('on', i === k)); const column = $('pic-push').querySelector('.column'); if (column) put(column, { left: k / 24 * NOW }); day.light(k);
  }
}

/* ---------- played ---------- */
/* What comes later is covered, and the page is as it was when it ends. what: the group of pictures that plays. */
function cut() {
  if (!film) return; clearInterval(film.timer); const { what } = film; film = null; $(what).classList.toggle('film', false); say('play-hours', '▶'); say('play-blocks', '▶');
}
function play(what, button_, places, each, does) {
  const mine = film?.what === what; if (film) { cut(); live(); } if (mine) return;
  let i = -1; film = { what, at: null, timer: setInterval(() => { i += 1; if (i >= places) { cut(); live(); return; } does(i); }, each) }; say(button_, '■'); $(what).classList.toggle('film', true);
}
$('play-hours').onclick = () => play('weeks', 'play-hours', 169, 42, (i) => { film.at = i * 4; $('weeks').style.setProperty('--cut', pc(1 - film.at / WINDOW)); $('hour').value = film.at; hour(); });
$('play-blocks').onclick = () => { const a = got.push; if (a.none !== undefined) return; play('today', 'play-blocks', 144, 40, (i) => {
  const p = i * 2 + 1, k = Math.floor(p / 12), dot = $('pic-push').querySelector('.now'); film.at = FIRST + k; $('today').style.setProperty('--cut', pc(1 - (p + 1) / 288 * NOW)); $('block').value = k; hour();
  const line = a.line.map((q) => q.move), top = fits(line, DAY); put(dot, { left: (p + 1) / 288 * NOW, top: .5 - line[p] / top * TALL }); $('pic-push').querySelectorAll('.push').forEach((e, j) => { e.hidden = j > k; });
}); };

/* ---------- live ---------- */
function ticker() { const on = state === 'live' && M.last > 0; say('last', on ? cost(M.last) : '–'); say('chg', on && M.chg !== null ? signed(M.chg / 100) : '–'); }
/* The trades of this moment: each comes from its side to the price. The larger, the more dollars. Only for the eye, and nothing moves if the system asks for less motion. */
function trades() {
  const box = $('trades'), all = M.tape, news = []; for (let i = all.length - 1; i >= 0 && all[i].T > told; i -= 1) if (!all[i].liq) news.push(all[i]); if (all.length) told = Math.max(told, all.at(-1).T);
  if (state !== 'live' || got.push.none !== undefined || film || document.hidden || still() || box.childElementCount > 40) return;
  for (const e of news.sort((a, b) => b.usd - a.usd).slice(0, 5)) {
    const size = held(3 + 15 * Math.sqrt(e.usd / COINS[coin]), 4, 20), dot = make('i', e.sell ? 'sold' : 'bought'); if (!dot.animate) return; dot.style.width = dot.style.height = size.toFixed(1) + 'px'; dot.style.left = pc(.08 + Math.random() * .84); box.append(dot);
    dot.animate([{ transform: 'translateY(' + (e.sell ? '-' : '') + (90 + Math.random() * 60).toFixed(0) + 'px)', opacity: 0 }, { opacity: .95, offset: .35 }, { opacity: .95, offset: .8 }, { transform: 'none', opacity: 0 }], { duration: 1100 + Math.random() * 500, easing: 'cubic-bezier(.5,0,.8,.6)' }).onfinish = () => dot.remove();
  }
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
  if (film?.what !== 'weeks') weeks();
}
function status(s) {
  state = s; document.body.dataset.state = s; say('status', { wait: 'Connecting', live: 'Live', none: 'No live data' }[s]);
  if (s === 'live') { since ??= M.now(); tick(); } live();
}
function start(k) {
  feed?.stop(); cut(); coin = k; shown = new Set(); told = 0; step = null; try { localStorage.setItem(KEPT, k); } catch {}
  const mine = M = new Market(k); since = null; past = Object.fromEntries(Object.keys(PAST).map((what) => [what, { rows: null, c: 0, next: 0, why: 'Asking Binance for the last weeks.', bad: false }]));
  for (const b of $('coins').children) b.setAttribute('aria-pressed', String(b.textContent === k));
  tick(); status('wait'); feed = new LiveFeed(M, (s) => { if (mine === M) status(s); });
}

/* ---------- controls ---------- */
/* Flat or 3D, kept for the next time */
let solid = false; try { solid = localStorage.getItem(VIEW) === '3D'; } catch {}
const day = city($('city'), $('towers'), [...$('turns').querySelectorAll('button')], (t) => { if (got.push.none !== undefined) return; pointed = t ? FIRST + t.hour : null; hour(); if (t) say('read-push', hm(t.t - 300e3) + ' to ' + hm(t.t) + ': ' + money(t.bought) + ' bought, ' + money(t.sold) + ' sold.'); });
function view(to, again) {
  solid = to; $('key').replaceChildren(...(to ? [['bought', 'More bought in these 5 minutes'], ['sold', 'More sold'], ['', 'The higher, the more was traded']] : [['bought', 'Buyers push from below'], ['sold', 'Sellers push from above'], ['', 'The longer, the more one side leads']]).map(([cls, text]) => make('span', '', ...(cls ? [make('i', cls)] : []), text))); show('lane-push', !to); show('city', to); show('turns', to); $('flat').setAttribute('aria-pressed', String(!to)); $('solid').setAttribute('aria-pressed', String(to));
  if (again) { try { localStorage.setItem(VIEW, to ? '3D' : 'flat'); } catch {} if (film) cut(); if (got.push.none === undefined) { DRAW.push(got.push, true); hour(); } }
}
$('flat').onclick = () => view(false, true); $('solid').onclick = () => view(true, true);
for (const k of WEEKS) $('use-' + k).onclick = () => { sessionStorage.setItem('valain-from', JSON.stringify({ coin, saw: new Date(c).toISOString().slice(0, 16).replace('T', ' ') + ' UTC, ' + got[k].saw(coin), data: got[k].data })); location.href = '/live'; };
const slid = (to) => { if (film) { cut(); live(); } chosen = to; hour(); };
$('hour').oninput = () => slid(Number($('hour').value)); $('block').oninput = () => slid(FIRST + Number($('block').value));
for (const [k, place] of [['trend', (x) => Math.round(x * WINDOW)], ['crowd', (x) => Math.round(x * WINDOW)], ['push', (x) => FIRST + held(Math.floor(x / NOW * 24), 0, LAST)]]) {
  const over = $('over-' + k); over.onpointermove = over.onpointerdown = (e) => { if (got[k].none !== undefined || film) return; const b = over.getBoundingClientRect(); pointed = place(held((e.clientX - b.x) / b.width)); hour(); };
  over.onpointerleave = over.onpointercancel = () => { pointed = null; hour(); };
}
{ const box = $('pic-jump'), to = (i) => { step = i; orders(); };
  box.onpointermove = box.onpointerdown = (e) => { const b = box.getBoundingClientRect(), y = held((e.clientY - b.y) / b.height); to(y > .46 && y < .54 ? null : held(Math.floor((y - (y > .5 ? .08 : 0)) / .046), 0, 19)); }; box.onpointerleave = box.onpointercancel = box.onblur = () => to(null);
  box.onkeydown = (e) => { const by = { ArrowUp: -1, ArrowDown: 1 }[e.key]; if (!by) return; e.preventDefault(); to(step === null ? (by < 0 ? 9 : 10) : held(step + by, 0, 19)); }; }
$('coins').append(...Object.keys(COINS).map((k) => button('', k, () => { if (k !== coin) start(k); })));
/* Back from another tab, or the PC has slept: is it still live, and is there a new hour? */
document.addEventListener('visibilitychange', () => { if (!document.hidden) { feed.check(); tick(); live(); } }); addEventListener('resize', () => day.paint());
setInterval(tick, 30e3); setInterval(() => { if (state === 'live' && !document.hidden) live(); }, 5000); setInterval(() => { if (!document.hidden) { ticker(); trades(); } }, 400);

view(solid); say('play-hours', '▶'); say('play-blocks', '▶');
let first = null; try { first = localStorage.getItem(KEPT); } catch {}
start(Object.keys(COINS).includes(first) ? first : 'BTC');
const j = await ask('/api/ideas'); say('total', j.error ?? total(j) + ' Each test of an idea adds at least one try.'); if (j.error) $('total').className = 'warn';
