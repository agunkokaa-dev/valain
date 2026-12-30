/* The Backtest page (P10.6, P10.18): the run that goes on now, and the ended ones. The answer first, then the account, its falls and its trades on one time axis.
   It can ask a run to stop. It can't start one. */
import { PARTS, account, around, date, groups, joined, lanes, lucky, months, move, nearest, number, only, paid, parts, periods, placed, scale, totals, within } from '/static/account.mjs';
import { $, ask, bars, button, clock, ended, figures, fill, lines, make, pc, picture, piles, say, show } from '/static/page.mjs';
import { RANDOM, alike, yardstick } from '/static/chance.mjs';
import { dropped, grown, move as moved, rise, rolled, still } from '/static/motion.mjs';
import { DRAWN, LEAST, MANY, MOST, BLOCK, counted, deep, hit, mixed, pillars, way } from '/static/orders.mjs';
import { candle, coins, count, day, length, money, random, read, some, span, tuned, values } from '/static/runs.mjs';
import { live } from '/static/tries.mjs';

const SPEEDS = { 1: 3, 3: 8, 8: 1 }, STATES = { running: 'running', done: 'finished', failed: 'failed', stopped: 'stopped' }, KEEP = ' All its tries stay in the record and count.';
let list = [], job = null, steps = [], saved = null, sure = false, wrong = ''; // saved: the trades of an ended run, or why there are none. wrong: why it couldn't be stopped
let place = null, speed = 1, timer = null; // place: how many steps are shown while it is played again
let sel = null, part = null, pin = null, at = null, now = null, rows = 60; // sel: the chosen days, part: only these trades, as ['Coin', 'SOL'], pin: the chosen trade, at: the day that is read. now: what is on the page. rows: how many the table shows
let film = null; // the timer while the account is drawn again day by day
const hidden = () => $('hide').checked && (job.state === 'running' || place !== null), limit = () => Number($('loss').value) / 100;

const wanted = () => Number(/^#\d{1,9}$/.test(location.hash) && location.hash.slice(1)) || list[0]?.number;
const stay = () => history.replaceState(null, '', '#' + job.number); // whoever looks at a run keeps it when a new one begins
const pause = () => { clearInterval(timer); timer = null; };
const ago = (t) => { const m = Math.max(0, Math.floor((Date.now() - new Date(t)) / 6e4)); return m < 60 ? some(m, 'minute', 'minutes') : some(Math.floor(m / 60), 'hour', 'hours') + ' and ' + some(m % 60, 'minute', 'minutes'); };
const moment = (t) => day(t.slice(0, 10)) + ', ' + t.slice(11, 16), share = (v) => (v * 100).toFixed(2) + '%', coin = (pair) => pair.replace(/USDT$/, '');
const whole = (v) => money(v).replace('.00', ''), price = (v) => v.toLocaleString('en-US', { maximumSignificantDigits: 10 });

/* ---------- the answer ---------- */
let popped = 0; // the newest combination that was shown
function answer(run, over) {
  const w = run.windows.findLast((x) => x.state !== 'waiting'), going = !over, end = run.end ?? {}, earned = (end.costs?.[1]?.profit ?? run.total), names = tuned(job.source);
  const learning = run.random ?? (w?.train && w.state === 'learning' ? w : null), cells = going && learning?.tries;
  let word, text, more = '';
  if (going) {
    word = run.random || !w || run.kind !== 'verdict' ? run.doing : 'Window ' + (run.windows.indexOf(w) + 1) + ' of ' + run.windows.length + ', ' + (w.state === 'trading' ? 'trading unseen days' : 'learning');
    text = run.kind === 'verdict' ? w && !run.random ? 'It tunes on ' + span(w.train) + (w.params ? ' and chose ' + values(w.params) : '') + '. Then it trades the ' + some(length(w.test), 'day', 'days') + ' after them once, without having seen them.' : run.random ? 'Each covers all the tested days. They show what the rules do without any tuning.' : '' : run.kind === 'hyperopt' ? 'The best of many always looks good on the days it was picked on.' : 'One setting over days that are known. A good result here proves nothing.';
    more = place === null ? 'Running for ' + ago(job.time) + '. It goes on if you close this page or Claude Code.' : 'A replay of the run of ' + clock(job.time) + '.';
  } else if (job.state !== 'done') {
    word = job.state === 'failed' ? 'It failed' : 'It was stopped'; text = (job.state === 'failed' ? 'Why: ' + (end.why || 'the reason is in the log of the runner') + '.' : run.end ? 'You stopped it.' : 'The program that did it has ended.') + KEEP;
  } else if (run.kind === 'verdict') {
    word = end.answer ?? 'Finished'; text = end.reason ?? '';
    more = [end.costs?.[1]?.sharpe != null && end.luck ? 'Yearly Sharpe ratio ' + end.costs[1].sharpe.toFixed(2).replace('-', '−') + '. After ' + some(end.luck.trials, 'try', 'tries') + ', luck alone could give about ' + end.luck.sharpe.toFixed(2) + '.' : '', run.random ? 'Of ' + some(run.random.tried, 'fixed setting', 'fixed settings') + ' over all the tested days, picked at random, ' + count(run.random.earned) + ' earned money.' : ''].filter(Boolean).join(' ');
  } else if (run.kind === 'hyperopt') {
    word = 'The search is finished'; text = some(run.windows[0].tried, 'combination', 'combinations') + ' tried, on ' + span(job.days) + '. None is called the best: the best of many always looks good on the days it was picked on.';
  } else {
    word = !(end.costs?.[1]?.trades ?? run.trades) ? 'No trade' : earned > 0 ? 'Earned, but on days you know' : earned < 0 ? 'Lost money after costs' : 'Neither earned nor lost'; text = 'One backtest with ' + (names.length ? 'the default values' : 'fixed values') + '. ' + (earned > 0 ? 'A good result here proves nothing yet: only new days can.' : KEEP.trim());
  }
  if (over && run.missing) more = ('Some steps could not be written down, so there is no picture of the account. ' + (end.costs ? 'The numbers are those of the report. ' : '') + more).trim();
  say('word', word); say('reason', text); say('more', more); show('learning', cells);
  if (cells) { say('tried', count(learning.tried) + ' of ' + some(learning.tries, 'combination', 'combinations') + ' tried' + (w?.train && !run.random && names.length ? ': ' + names.join(' and ') : '')); fill($('cells'), Array.from({ length: learning.tries }, (_, i) => i < learning.tried ? 'on' : ''), (on) => make('i', on)); if (learning.tried !== popped) { popped = learning.tried; moved($('cells').children[popped - 1], [{ transform: 'scale(.3)' }, { transform: 'none' }], 260); } }
  const scores = over && run.kind === 'verdict' && job.state === 'done' ? saved?.scores : null;
  fill($('scores'), (scores ?? []).map(({ name, result, needed, met, score, limit: most }) => [name, result, needed, met, score, most]), ([name, result, needed, met, score, most]) => {
    const bar = make('div', ''), full = make('i', ''), line = make('b', ''); full.style.width = pc(Math.max(0, Math.min(1, score ?? 0))); line.style.left = pc(most); bar.append(full, line);
    return make('div', met ? 'meter' : 'meter miss', make('span', '', name), make('span', '', make('strong', '', result), met ? ' ✓' : ' ✕', ' needs ' + needed), bar);
  });
  fill($('words'), over ? [...(run.kind === 'verdict' && job.state === 'done' && !scores ? [ended('The three scores aren’t shown: ' + (saved ? saved.error ?? 'the report of this verdict is gone' : 'this run saved none'))] : []), ...(saved?.words ?? [])] : [], (text) => make('p', '', text));
}

/* ---------- the numbers ---------- */
function sums(run, over) {
  const { a, trades } = now, days = sel ?? (a ? [a.first, a.last] : null), end = over ? run.end ?? {} : {}, off = hidden(), known = a && !run.missing ? totals(a, trades && within(trades, sel), days) : { profit: end.costs?.[1]?.profit ?? null, fall: end.honest?.worst_fall_share ?? null, trades: trades && trades.length, won: trades && trades.filter((t) => t.profit > 0).length, costs: trades && trades.reduce((s, t) => s + t.profit - move(t), 0) };
  const all = !sel && !part && over ? end.costs?.[1] : null, n = known.trades ?? all?.trades ?? (sel ? null : run.trades), held = !sel && !part && end.honest?.holding, none = '–', some_ = part ? 'not known for some trades only' : 'not known';
  show('every', part); say('scope', (part ? 'Only ' + part[1] + ': ' : '') + (sel ? span(sel.map(date)) : over ? 'All tested days' + (a && !run.missing ? ', ' + span([date(a.first), date(a.first + a.days.length - 1)]) : '') : 'So far, ' + some(a?.days.length ?? 0, 'tested day', 'tested days')));
  const rows = [['After real costs', all ? money(all.profit) : known.profit === null ? none : money(known.profit), 'USDT'],
    ['Just holding', held == null || held === false ? none : money(held), sel || part ? 'known for all days and trades only' : held == null ? 'not known' : 'USDT, the same coins and money'],
    ['Trades', n == null ? none : count(n), n == null ? 'not known' : n < 30 ? 'too few to say much' : sel ? 'closed on these days' : 'closed'],
    ['Won', known.trades ? Math.round(100 * known.won / known.trades) + '%' : none, known.trades ? count(known.won) + ' of ' + count(known.trades) : known.trades === 0 ? 'no trade' : 'not known'],
    ['Largest fall', known.fall === null ? none : share(known.fall), known.fall === null ? some_ : 'below the highest balance before it'],
    ['Costs', known.costs == null ? none : money(known.costs), known.costs == null ? 'not known' : 'USDT, in the result already']];
  rolled($('sums'), () => fill($('sums'), rows.map(([k, v, s]) => off ? [k, none, 'hidden until the end'] : [k, v, s]), ([k, v, s]) => make('div', '', make('dt', '', k), make('dd', '', v, make('small', '', s)))));
  show('differ', sel !== null && !part && !off);
}

/* ---------- the picture ---------- */
const label = (text, where, cls = '') => { const s = make('span', cls, text); Object.assign(s.style, where); return s; }, marks = ({ marks: all, y }) => lines(all.map((v) => ({ at: y(v), text: whole(v), zero: !v })));
function chart(run, over, fresh = false) {
  const { a, trades } = now, l = now.l = lanes(a, trades, limit()), n = a.days.length, last = n / (a.last + 1 - a.first), off = hidden();
  const dot = now.dot = make('b', over ? '' : 'beat'); if (n) Object.assign(dot.style, { left: pc(last), top: pc(l.money.y(a.sums.at(-1))) });
  say('account-name', part ? 'These trades added up, after real costs, USDT' : 'Account after real costs, USDT');
  const none = (text) => make('p', 'nothing', text), wait = off ? 'Hidden until the end' : 'No tested day yet';
  if (off || !n) for (const id of ['account', 'falls']) $(id).replaceChildren(none(wait));
  else {
    $('account').replaceChildren(...marks(l.money), picture((part ? 'These trades after ' : 'The account after ') + some(n, 'day', 'days') + ': ' + money(a.sums.at(-1)) + ' USDT', [['area', l.line.area], ['plus', l.line.plus], ['minus', l.line.minus]]), dot);
    if (!a.falls) $('falls').replaceChildren(none('Not known for some trades only')); else {
    const mark = make('i', 'mine'), text = label('−' + $('loss').value + '%', { top: pc(l.under(limit())) }, 'mark mine-mark'); mark.style.top = pc(l.under(limit()));
    $('falls').replaceChildren(...lines(l.deep.filter((v) => Math.abs(v - 100 * limit()) > l.deep.at(-1) / 8).map((v) => ({ at: v / l.deep.at(-1), text: v ? '−' + v + '%' : '0', zero: !v }))), picture('How far the account was below its highest balance', [['fallen', l.fallen], ['fell', l.falls]]), mark, text); }
  }
  $('closed').replaceChildren(...(trades?.length && !off ? [...marks(l.each), picture(some(trades.length, 'trade', 'trades') + ', each at the day it closed and with its result', [['won', l.won[0]], ['lost', l.lost[0]], ['won spots', l.won[1]], ['lost spots', l.lost[1]]]), make('b', 'ring')] : [none(off ? wait : trades ? 'No trade' : !over ? 'The trades come when the run has ended' : ended('The trades can’t be shown: ' + (saved?.error ?? 'this run saved none')))]));
  show('own', !off && n && a.falls); $('years').replaceChildren(...now.periods.filter(([, from], i, all) => i === all.length - 1 || l.x(all[i + 1][1]) - l.x(from) > .06).map(([name, from]) => label(name, { left: pc(l.x(from)) })));
  for (const id of ['account', 'falls', 'closed']) $(id).classList.toggle('fresh', fresh); // only a run that was just opened draws itself
}
/* The buttons for a period: all of it, each year, and each test window at its place */
function choices(run) {
  const { a, l } = now, same = (days) => String(days) === String(sel), last = a.first + a.days.length - 1, pick = (days) => () => { choose(same(days) ? null : days); };
  const box = $('periods'), had = box.contains(document.activeElement) && document.activeElement.textContent, wins = $('wins'), old = wins.contains(document.activeElement) && document.activeElement.textContent;
  box.replaceChildren(...[['All days', null], ...now.periods.map(([name, from, to]) => [name, [from, to]])].map(([name, days]) => { const b = button('', name, days ? pick(days) : () => choose(null)); b.setAttribute('aria-pressed', String(days ? same(days) : !sel)); b.disabled = days !== null && days[0] > last; return b; }));
  const tests = job.kind === 'verdict' ? run.windows : []; show('wins', tests.length > 0); show('key', tests.length > 0 && !hidden() && !part);
  wins.replaceChildren(...tests.map((w, i) => {
    const days = w.test.map(number), done = w.profit !== null, state = !done ? '' : hidden() || part ? 'done' : w.profit > 0 ? 'won' : w.profit < 0 ? 'lost' : 'done', b = button(state, String(i + 1), pick(days));
    Object.assign(b.style, { left: pc(l.x(days[0])), width: pc(l.x(days[1] + 1) - l.x(days[0])) }); b.disabled = !done; b.setAttribute('aria-pressed', String(same(days)));
    b.setAttribute('aria-label', 'Window ' + (i + 1) + ', ' + span(w.test) + (!done ? ', not tested yet' : hidden() || part ? ', done' : ', ' + money(w.profit) + ' USDT')); return b;
  }));
  if (had) [...box.children].find((b) => b.textContent === had)?.focus(); if (old) [...wins.children].find((b) => b.textContent === old)?.focus();
}
/* What is chosen: the days outside of it are darker, and its trade has a ring */
function chosen(days = sel) {
  const { l } = now, spot = l.spots.find((s) => s.t === pin), ring = $('closed').querySelector('.ring');
  $('before').style.width = pc(days ? l.x(days[0]) : 0); $('after').style.width = pc(days ? 1 - l.x(days[1] + 1) : 0);
  if (ring) { ring.hidden = !spot; if (spot) Object.assign(ring.style, { left: pc(spot.x), top: pc(spot.y) }); }
}
function tell(run) {
  const { a, l } = now, last = a.first + a.days.length - 1, off = hidden(); $('cross').hidden = at === null || off;
  if (off || !a.days.length) { say('read', ''); return; }
  if (at !== null) { at = Math.max(a.first, Math.min(last, at)); $('cross').style.left = pc(l.x(at + 1)); say('read', day(date(at)) + (part ? ': these trades had made ' + money(a.sums[at - a.first]) + ' USDT by then.' : ': account ' + money(a.sums[at - a.first]) + ' USDT, ' + share(a.falls[at - a.first]) + ' below its highest balance.')); return; }
  const w = sel && run.windows.findIndex((x) => x.train && x.profit !== null && String(x.test.map(number)) === String(sel)), one = run.windows[w];
  say('read', one ? 'Window ' + (w + 1) + ': tuned on ' + span(one.train) + (one.params ? ', it chose ' + values(one.params) : '') + '. ' + (part ? '' : 'Then ' + money(one.profit) + ' USDT on ' + some(length(one.test), 'day', 'days') + ' it had not seen.') : sel ? 'Press the same button again, or “All days”, to see everything.' : 'Move over the picture to read a day. Drag to choose a period. Click a trade to open it.');
}
/* The account once more, day by day, all of it or the chosen period (P10.25). Everything is drawn already, and what comes later is covered. */
const FRAMES = 200, FRAME = 50; // 10 seconds
function cut() { clearInterval(film); film = at = null; $('lanes').classList.toggle('film', false); say('film', 'Watch it run again'); }
function uncut() { if (!film) return; cut(); chart(now.run, now.over); chosen(); tell(now.run); }
$('film').onclick = () => {
  if (film) { uncut(); return; }
  const { a, l } = now, [from, to] = sel ?? [a.first, a.first + a.days.length - 1], end = Math.min(to, a.first + a.days.length - 1); let frame = 0;
  const next = () => {
    frame += 1; if (frame > FRAMES) { uncut(); return; }
    at = Math.max(from, from - 1 + Math.round((end + 1 - from) * frame / FRAMES)); tell(now.run); $('lanes').style.setProperty('--cut', pc(1 - l.x(at + 1)));
    Object.assign(now.dot.style, { left: pc(l.x(at + 1)), top: pc(now.l.money.y(a.sums[at - a.first])) });
  };
  $('read').setAttribute('aria-live', 'off'); $('lanes').classList.toggle('film', true); say('film', 'Stop'); film = setInterval(next, FRAME); next();
};
function choose(days) { sel = days; rows = 60; stay(); draw(); }
function pick(name) { part = String(name) === String(part) ? null : name; rows = 60; stay(); draw(); }

/* ---------- the chosen trade ---------- */
const kept = new Map(); let turn = 0; // the candles that are here already. turn: an answer that comes too late is dropped
function trade() {
  const mine = now.trades && !hidden() ? within(now.trades, sel) : []; show('trade', mine.length > 0); if (!mine.length) { pin = null; return; }
  if (!mine.includes(pin)) pin = mine.at(-1);
  const t = pin, i = mine.indexOf(t), paid = t.costs, row = (name, v) => [name, money(v)];
  say('trade-name', coin(t.pair) + ' ' + t.side); say('which-trade', count(i + 1) + ' of ' + count(mine.length)); say('earned', money(t.profit) + ' USDT'); $('earned').classList.toggle('violet', t.profit > 0);
  $('facts').replaceChildren(...figures([['In', moment(t.opened)], ['at', price(t.open_price)], ['Out', moment(t.closed)], ['at', price(t.close_price)], ['Ended by', t.exit], ['Stop', price(t.stop)], ...(t.take_profit === null ? [] : [['Take-profit', price(t.take_profit)]]), row('Price move', move(t)),
    ...(paid ? [row('Fees', -paid.fees), row('Funding', paid.funding), row('Market impact', -paid.impact), ...(paid.liquidation ? [row('Liquidation', paid.liquidation)] : [])] : [row('All costs', t.profit - move(t))]), ...(t.flag ? [['At real costs', t.flag]] : [])]));
  $('last').disabled = i === 0; $('next').disabled = i === mine.length - 1;
  $('last').onclick = () => go(mine[i - 1], 'last'); $('next').onclick = () => go(mine[i + 1], 'next');
  candles(t);
}
function go(t, from) { pin = t; stay(); chosen(); trade(); if (from && $(from).disabled) $(from === 'last' ? 'next' : 'last').focus(); }
async function candles(t) {
  const mine = turn += 1, key = job.number + ' ' + t.i; let got = kept.get(key);
  if (!got) { got = await ask('/api/runs/' + job.number + '/candles?trade=' + t.i); if (mine !== turn) return; if (!got.error) { if (kept.size > 50) kept.clear(); kept.set(key, got); } }
  if (!got.candles?.length) { $('candles').replaceChildren(make('p', 'nothing', 'No candles')); say('candle', ended('The candles of this trade can’t be shown: ' + (got.error ?? 'there are none'))); return; }
  const bars = joined(got.candles), c = around(bars, t), size = [...new Set(bars.map((b) => b[5]))].sort((a, b) => a - b), named = (m) => m < 60 ? some(m, 'minute', 'minutes') : m < 1440 ? some(m / 60, 'hour', 'hours') : some(m / 1440, 'day', 'days');
  const spot = ([x, y], cls) => { const b = make('b', cls); Object.assign(b.style, { left: pc(x), top: pc(y) }); return b; }, close = Math.abs(c.entry[1] - c.exit[1]) < .1, stop = make('i', 'mine'); if (c.stop !== null) stop.style.top = pc(c.stop);
  $('candles').replaceChildren(picture('The price around this trade', [['down', c.down[0]], ['up', c.up[0]], ['down full', c.down[1]], ['up full', c.up[1]]]), ...(c.stop === null ? [] : [stop, label('stop', { top: pc(c.stop) }, 'mark mine-mark')]), spot(c.entry, 'in'), spot(c.exit, 'out'), label(close ? 'in, out' : 'in', { top: pc(c.entry[1]) }, 'mark'), ...(close ? [] : [label('out', { top: pc(c.exit[1]) }, 'mark')]));
  say('candle', 'One candle: ' + size.map(named).join(' or ') + '.' + (c.far ? ' The stop is far ' + c.far + ', so it isn’t drawn.' : ''));
}

/* ---------- looked into (P10.19) ---------- */
function money_() {
  const mine = within(now.all, sel), box = $('froms'), had = box.contains(document.activeElement) && document.activeElement.dataset.of, made = [];
  grown(box, () => box.replaceChildren(...Object.keys(PARTS).map((by) => make('div', '', make('h4', '', by), ...bars(parts(mine, by).map(([name, v, n, won]) => [name, v, some(n, 'trade', 'trades') + ', ' + count(won) + ' won']), (...inside) => { const name = [by, inside[0].textContent], b = button('source', '', () => pick(name)); b.dataset.of = name.join(' '); b.replaceChildren(...inside); b.setAttribute('aria-pressed', String(String(name) === String(part))); made.push(b); return b; })))));
  if (had) made.find((b) => b.dataset.of === had)?.focus();
}
function costs(run) {
  const mine = now.trades && within(now.trades, sel), saved_ = run.end?.costs, whole = !sel && !part, twice = saved_?.[2]?.profit; show('luck', mine?.length);
  const paid_ = (list) => grown($('costs'), () => $('costs').replaceChildren(...bars(list)));
  if (!mine) { paid_(saved_.map((c) => [c.name, c.profit])); say('double', ''); return; }
  const total = mine.reduce((s, t) => s + t.profit, 0); paid_([...paid(mine), ['After real costs', total]]);
  say('double', 'At double fees: ' + (whole && twice != null ? money(twice) + ' USDT, from a run of its own.' : whole ? 'not known.' : 'known for all days and trades together only.') + (mine.length && !mine[0].costs ? (job.kind === 'backtest' ? ' A backtest saves no single costs' : ' The report with the single costs is gone') + ', so here they are one figure.' : ''));
  const left = lucky(mine), gone = left.findIndex((v) => v <= 1e-9), best = left.length - 1;
  say('lucky-said', !mine.length ? '' : gone === 0 ? 'These trades earned nothing, also with the best ones.' : gone > 0 ? 'Yes, on ' + (gone === 1 ? 'one' : count(gone)) + ' of ' + count(mine.length) + ': without ' + (gone === 1 ? 'its best trade' : 'its best ' + gone + ' trades') + ' nothing would be left.' : 'Not on its best ' + best + ' alone: without them it would still have earned.');
  grown($('lucky'), () => $('lucky').replaceChildren(...bars(left.map((v, i) => [i ? 'Without the best' + (i > 1 ? ' ' + i : '') : 'All ' + count(mine.length), v]))));
}
function table() {
  const mine = now.trades ? within(now.trades, sel) : []; if (!$('all').open) return;
  const held = (t) => { const h = (Date.parse(t.closed) - Date.parse(t.opened)) / 36e5; return h < 48 ? some(Math.round(h * 10) / 10, 'hour', 'hours') : some(Math.round(h / 2.4) / 10, 'day', 'days'); };
  fill($('rows'), mine.slice(0, rows).map((t) => [job.number, t.i]), ([, i]) => { const t = now.all[i], th = make('th', '', button('link', (i + 1) + '. ' + coin(t.pair) + ' ' + t.side, () => { go(now.all[i]); $('trade').scrollIntoView({ block: 'center' }); $('trade').focus(); })); th.scope = 'row'; return make('tr', '', th, ...[moment(t.opened), moment(t.closed), held(t), t.exit, money(t.profit)].map((v) => make('td', '', v))); });
  show('more-rows', rows < mine.length); say('shown', count(Math.min(rows, mine.length)) + ' of ' + some(mine.length, 'trade', 'trades'));
}
/* A finished run without these numbers is told from one that hasn't ended.
   About the human only (P9.6): the largest fall and how many starting months hit the limit are the saved ones, the boxes are worked out from the days by the same rule */
function living(run) {
  const honest = (now.over && run.end?.honest) || (now.over && job.state === 'done' ? { fall_share: 0 } : null), limit_ = Number($('loss').value), budget = Math.max(0, Number($('budget').value) || 0), l = live({ number: job.number, honest }, budget, limit_), [bar, mark] = $('fall').children, { starts, watched } = honest?.survival ?? {};
  say('could', l.title); say('worst', l.text); show('fall', l.share != null); show('bar', l.share != null); 
  if (l.share != null) { bar.className = l.over ? 'over' : ''; bar.style.width = pc(Math.min(1, l.share / .4)); mark.style.left = pc(limit_ / 40); }
  const all = starts && now.whole && !run.missing ? months(now.whole, job.wallet, limit(), watched) : []; let year = '';
  say('starts', l.starts + (starts && !all.length ? ' Which months they are can’t be shown: in the file of this run a step is missing.' : '')); show('fresh', all.length); show('other', l.starts);
  $('months').replaceChildren(...all.flatMap(({ day: d, hit }) => {
    const box = make('span', hit === null ? '' : 'hit', make('b', '', ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][d.slice(5, 7) - 1]), make('small', '', hit === null ? 'no' : some(hit, 'day', 'days'))); box.style.gridColumnStart = String(Number(d.slice(5, 7)) + 1);
    const first = d.slice(0, 4) !== year; year = d.slice(0, 4); return first ? [make('em', '', year), box] : [box];
  }));
  orders();
}

/* The days of this run in another order, many times (P10.29): how far each account fell, next to the human's own limit. About the human only, as all of this card: no choice above changes it. */
const COMING = 160, COME = 60; // 10 seconds until all are there
let mix = null, coming = null; // mix: the mixed accounts of the run that is open. coming: the timer while they come one by one
function halt() { clearInterval(coming); coming = null; if (mix) mix.seen = MANY; }
function blend(n) {
  const { falls, lines: all, own } = mixed(now.whole.days, job.wallet, n), { marks, y } = scale([...own, ...all.flat()]);
  mix = { of: job.number + ' ' + job.time, n, seen: MANY, marks, y, falls, lines: all.map((l) => way(l, y)), own: way(own, y), high: 1.2 * Math.max(...counted(falls)), ...deep(falls) };
}
function orders() {
  const a = now.whole, fit = now.over && job.state === 'done' && a && !now.run.missing, enough = fit && a.days.length >= LEAST; show('order', fit); show('mixed', enough); if (!fit) return;
  say('order-said', enough ? 'A backtest is only one order of its days. Here its ' + count(a.days.length) + ' days are mixed again, ' + count(MANY) + ' times, in pieces of ' + BLOCK + ' days, so that bad days that came together stay together. Some pieces come twice, others not at all.' : 'With fewer than ' + LEAST + ' tested days there is too little to mix.'); if (!enough) return;
  if (mix?.of !== job.number + ' ' + job.time) blend(1);
  const mine = Math.round(100 * limit()), falls = mix.falls.slice(0, mix.seen), n = falls.filter((v) => hit(v, limit())).length, drawn = mix.lines.slice(0, mix.seen), of = (past) => drawn.filter((_, i) => hit(mix.falls[i], limit()) === past).join(''), found = counted(falls), real = Math.max(0, ...a.falls), budget = Math.max(0, Number($('budget').value) || 0);
  say('past', (n ? count(n) : 'None') + ' of ' + some(falls.length, 'mixed account', 'mixed accounts') + ' hit your limit of ' + mine + '%'); say('come', coming ? 'Stop' : 'Watch them one by one');
  say('orders-name', 'The backtest and ' + DRAWN + ' of the accounts over ' + count(a.days.length) + ' days, after real costs, USDT');
  $('orders').replaceChildren(...marks(mix), picture('The backtest and ' + drawn.length + ' mixed accounts', [['calm', of(false)], ['past', of(true)], ['newest', coming && mix.seen <= DRAWN ? drawn.at(-1) : ''], ['real', mix.own]]));
  const at = (v) => pc(Math.min(v, MOST + .5) / (MOST + 1)), post = (cls, text, v) => { const line = make('i', 'this ' + cls), word = make('span', 'this-word ' + cls, text); line.style.left = at(v); if (v > MOST / 2) word.style.right = pc(1 - Math.min(v, MOST + .5) / (MOST + 1)); else word.style.left = at(v); return [line, word]; };
  $('deepest').replaceChildren(...[0, 10, 20, 30, 40].map((v) => label(v + '%' + (v === MOST ? '+' : ''), { left: at(v) }, 'under')), picture('Their largest falls: ' + n + ' at ' + mine + '% or more, ' + (falls.length - n) + ' at less', [['calm', pillars(found, mix.high, 0, mine)], ['past', pillars(found, mix.high, mine, MOST + 1)]]), ...post('bear', 'Your limit', mine), ...post('real', 'The backtest', 100 * real));
  const middle = Math.round(100 * mix.middle), bad = Math.round(100 * mix.bad); // whole percents: another mix moves the 1 in 20 by about 2
  fill($('depths'), [['The backtest fell', share(real), 'from its highest balance, at most'], ['The middle account fell', middle + '%', 'half of them fell less'], ['1 in 20 fell about', bad + '%', 'or more, from their highest balance'], ['Of your budget that is', count(Math.round(budget * bad / 100)), 'USDT of ' + count(budget) + ', for 1 in 20']], ([k, v, s]) => make('div', '', make('dt', '', k), make('dd', '', v, make('small', '', s))));
}
$('come').onclick = () => {
  if (coming) { halt(); orders(); return; }
  let tick = 0; mix.seen = 1; coming = setInterval(() => { tick += 1; mix.seen = Math.ceil(MANY * (tick / COMING) ** 3); if (tick >= COMING) halt(); orders(); }, COME); orders();
};
$('remix').onclick = () => { halt(); blend(mix.n + 1); orders(); };

/* The random rules of P7.12 behind a backtest that had the same conditions (P10.21) */
function yard(profit, trades) {
  say('yard-said', yardstick(profit, trades, random(job))); piles($('yard-piles'), RANDOM, { mine: { value: profit, text: 'This run, ' + money(profit) } });
}

/* ---------- the page ---------- */
function terminal(run) {
  const box = $('log'), below = box.scrollHeight - box.scrollTop - box.clientHeight < 30 || !box.childElementCount, off = hidden();
  box.replaceChildren(...run.log.map((l) => make('div', l.result && off ? 'head' : l.look, l.result && off ? '  the result is hidden until the end' : l.text)));
  if (below) box.scrollTop = box.scrollHeight;
}
/* A run opens: its scores fill up and its windows appear one after the other. The lines draw themselves (app.css). */
function opened() {
  if (still()) return; [...$('scores').querySelectorAll('i')].forEach((e, i) => moved(e, [{ width: 0 }, { width: e.style.width }], 700, 200 + i * 110));
  [...$('wins').children].forEach((e, i) => { e.style.transformOrigin = 'left'; moved(e, [{ transform: 'scaleX(0)' }, { transform: 'none' }], 260, i * 45); }); dropped($('yard-piles'));
}
function draw(fresh = false) {
  if (film) cut(); halt();
  show('lead', job); show('none', !list.length);
  for (const id of ['made', 'answer', 'figures', 'picture', 'ends', 'living', 'from', 'yard', 'all', 'terminal', 'playing', 'stopping', 'hiding', 'sure']) if (!job || id !== 'sure') show(id, false);
  if (!job) return;
  const going = job.state === 'running'; show('answer', true); show('stopping', going); show('sure', going && sure); $('stop').disabled = job.stopping; say('stop', job.stopping ? 'Stopping…' : 'Stop this run');
  say('cost', 'What it tried so far stays in the record and counts, and it can’t go on later.' + (job.exam ? ' The exam counts as taken.' : ''));
  if (job.exam) {
    say('title', 'Exam ' + job.exam); say('about', ''); say('word', (job.window ? 'Window ' + job.window + ' of ' + job.of : 'Starting') + (going ? '' : ', ' + STATES[job.state]));
    say('reason', 'No day and no result of an exam is shown here. When it has ended, your agent gets the report.'); say('more', ''); show('learning', false); fill($('scores'), [], String); fill($('words'), [], String); return;
  }
  const again = place !== null, over = !going && !again, run = read(again ? { ...job, state: 'running' } : job, again ? steps.slice(0, place) : steps), a = account(run, job.wallet);
  const every = over && a && saved?.trades ? placed(saved.trades, run) : null; if (!a || run.missing) sel = null; if (!every || run.missing) part = null;
  const mine = every && (part ? every.filter((t) => PARTS[part[0]](t) === part[1]) : every);
  now = { a: part ? only(a, mine) : a, whole: a, run, over, all: every, trades: mine, periods: a ? periods(a) : [] }; if (pin) pin = mine?.find((t) => t.i === pin.i) ?? null;
  show('made', job.made_up); say('title', (going ? 'Live: ' : '') + job.strategy);
  say('about', 'Run ' + job.number + ', ' + { backtest: 'a backtest', hyperopt: 'a search for values', verdict: 'a verdict' + (run.windows.length ? ' in ' + some(run.windows.length, 'window', 'windows') : '') }[job.kind] + (job.made_up ? ' on made-up data' : ' on practice days') + ', ' + clock(job.time) + '. ' + coins(job.pairs) + ', ' + candle(job.timeframe).replace(/^1 /, '1-').replace(/s$/, '').replace(' ', '-') + ' candles, ' + count(job.wallet) + ' USDT, ' + count(job.stake_amount) + ' per trade, at most ' + job.max_open_trades + ' open. ' + (tuned(job.source).length ? (job.kind === 'backtest' ? 'Could be tuned: ' : 'Tuned: ') + tuned(job.source).join(', ') + '. ' : '') + (job.idea ? 'Idea ' + job.idea + '.' : 'No idea is named.'));
  answer(run, over); show('hiding', !over);
  const any = a !== null && (run.done.length > 0 || !over), drawn = any && !run.missing;
  if (any || run.end?.costs) { show('figures', true); sums(run, over); }
  if (drawn) { show('picture', true); chart(run, over, fresh); trade(); choices(run); chosen(); tell(run); show('film', over && a.days.length > 1); }
  if (drawn || (over && run.end?.honest)) { show('living', true); living(run); }
  if (over && run.end?.costs) { show('ends', true); costs(run); }
  if (over && job.state === 'done' && alike(job) && run.end?.costs) { show('yard', true); yard(run.end.costs[1].profit, run.end.costs[1].trades); }
  if (drawn && now.all?.length) { show('from', true); money_(); show('all', true); table(); }
  show('terminal', true); terminal(run); show('again', !going && steps.some((s) => s.event === 'try'));
  show('playing', again); say('play', timer ? 'Pause' : 'Play'); say('speed', speed + 'x'); $('speed').setAttribute('aria-label', 'Speed: ' + speed + ' times'); $('slider').max = steps.length; $('slider').value = place ?? 0;
  if (fresh) opened();
}

let drawn = '', drawn_ = false; // drawn_: something was drawn since the page opened
function open(j, result) {
  const fresh = job?.number !== j.number || job.time !== j.time, over = !fresh && job.state === 'running' && j.state !== 'running'; // it has just ended, so the whole of it draws itself
  if (fresh) { pause(); steps = []; place = null; sure = false; drawn = ''; sel = part = pin = at = null; rows = 60; saved = null; }
  steps.push(...j.steps); job = j; if (j.state !== 'running' || j.stopping) wrong = ''; if (j.state !== 'running') sure = false; if (result) saved = result;
  const state = [j.number, j.state, j.stopping, j.window, steps.length, j.state === 'running' && ago(j.time || Date.now())].join();
  if (state !== drawn) { const first = !drawn_; drawn_ = true; drawn = state; draw(fresh || over); if (first) rise(); }
}

let round = 0, busy = false;
const trouble = (text = '') => say('problem', wrong || text);
function menu() {
  const n = wanted(), there = list.findIndex((r) => r.number === n), known = there < 0 && n ? [...list, { number: n, error: 'x' }] : list, had = ['older', 'newer'].find((id) => $(id) === document.activeElement); show('choose', list.length);
  const named = (r) => r.number + '. ' + (r.error ? 'can’t be read' : r.exam ? 'Exam ' + r.exam + ', ' + STATES[r.state] : r.strategy + (r.idea ? ', idea ' + r.idea : '') + (r.made_up ? ', made-up data' : '') + (r.state === 'failed' || r.state === 'stopped' ? ', ' + STATES[r.state] : ''));
  fill($('which'), groups(known).map(([name, runs]) => [name, runs.map((r) => [r.number, named(r), r.number === n])]), ([name, runs]) => { const g = make('optgroup', '', ...runs.map(([value, text, on]) => { const o = make('option', '', text); o.value = value; o.selected = on; return o; })); g.label = name; return g; });
  const on = list.find((r) => r.state === 'running'); show('going', list.length && on?.number !== n); show('see', on); $('going').classList.toggle('on', Boolean(on)); $('see').onclick = () => { location.hash = on.number; $('lead').scrollIntoView(); };
  say('going-said', on ? (on.exam ? 'Exam ' + on.exam : 'Run ' + on.number + ', ' + on.strategy + ',') + ' is going on now.' : 'Nothing is running now. Your agent starts the runs, and while one goes you can watch it here live. Each run is a try and counts.');
  for (const [id, to] of [['older', there + 1], ['newer', there - 1]]) { const r = there < 0 ? null : list[to]; $(id).disabled = !r; $(id).onclick = () => { location.hash = r.number; }; }
  if (had && $(had).disabled) $(had === 'older' ? 'newer' : 'older').focus();
}
async function look() {
  if (busy) return;
  busy = true;
  try {
    if (round % 5 === 0) { const j = await ask('/api/jobs'); trouble(j.error); if (j.jobs) list = j.jobs; menu(); }
    round += 1;
    const n = wanted();
    if (!n) { job = null; draw(); return; }
    if (job?.number === n && job.state !== 'running' && drawn) return;
    const j = await ask('/api/jobs/' + n + '?after=' + (job?.number === n ? steps.length : 0)); if (n !== wanted()) return;
    if (j.error) { trouble(j.error); if (job?.number !== n) { job = null; draw(); } return; }
    if (job?.number === n && job.time !== j.time) { job = null; return; }
    const result = j.state !== 'running' && !j.exam && j.steps.at(-1)?.saved ? await ask('/api/runs/' + n) : null; if (n !== wanted()) return; if (result?.lost) { trouble(result.error); return; } // the trades are there from the start, with all other numbers
    trouble(); open(j, result);
  } finally { busy = false; }
}

function play() { pause(); stay(); if (place >= steps.length) place = 0; timer = setInterval(() => { place = Math.min(steps.length, place + speed); if (place >= steps.length) pause(); draw(); }, 100); draw(); }
$('play').onclick = () => { if (timer) { pause(); draw(); } else play(); };
$('speed').onclick = () => { speed = SPEEDS[speed]; draw(); };
$('slider').oninput = (e) => { pause(); place = Number(e.target.value); draw(); };
$('watch').onclick = () => { place = 0; sel = at = null; play(); $('word').scrollIntoView({ block: 'center' }); $('play').focus(); };
$('result').onclick = () => { pause(); place = null; draw(); $('word').focus(); };
$('hide').onchange = () => draw();
$('which').onchange = (e) => { location.hash = e.target.value; };
addEventListener('hashchange', () => { round = 0; wrong = ''; look(); });
$('stop').onclick = () => { sure = true; wrong = ''; trouble(); draw(); $('no').focus(); };
$('no').onclick = () => { sure = false; draw(); $('stop').focus(); };
$('yes').onclick = async () => {
  sure = false; const j = await ask('/api/jobs/' + job.number + '/stop', { method: 'POST' });
  if (j.error) { wrong = j.error; trouble(); } else job.stopping = j.stopping;
  draw(); $('word').focus();
};
$('every').onclick = () => { pick(part); $('scope').focus(); };
$('all').ontoggle = () => { if (now) table(); };
$('more-rows').onclick = () => { rows += 60; table(); if ($('more-rows').hidden) $('all-rows').focus(); };
/* Kept in this browser only: neither the app's server nor the agent gets to know it. */
for (const [id, start] of [['budget', '1000'], ['loss', '10']]) {
  $(id).value = localStorage.getItem('valain-' + id) ?? start;
  $(id).oninput = () => { localStorage.setItem('valain-' + id, $(id).value); say('share', $('loss').value + '%'); if (!now || $('living').hidden) return; living(now.run); if (!$('picture').hidden) { chart(now.run, now.over); chosen(); } };
}
say('share', $('loss').value + '%');

/* ---------- mouse, finger and keys on the picture ---------- */
{
  const over = $('over'); let from = null, dragged = null;
  const day_ = (e) => { const b = over.getBoundingClientRect(); return Math.min(now.a.first + now.a.days.length - 1, now.l.day((e.clientX - b.x) / b.width)); };
  const near = (e) => { const b = $('closed').getBoundingClientRect(); return e.clientY < b.y - 10 || hidden() ? null : nearest(sel ? now.l.spots.filter((s) => within([s.t], sel).length) : now.l.spots, e.clientX - b.x, e.clientY - b.y, b.width, b.height); };
  over.onpointerdown = (e) => { uncut(); if (e.button || !now.a.days.length || hidden()) return; from = e.clientX; dragged = null; };
  over.onpointermove = (e) => {
    if (film || !now.a.days.length || hidden()) return;
    if (!e.buttons && from !== null) { from = dragged = null; chosen(); } // it was let go outside of the window
    $('read').setAttribute('aria-live', 'off');
    if (from !== null && (dragged || Math.abs(e.clientX - from) > 6)) { if (!dragged) over.setPointerCapture(e.pointerId); dragged = [day_({ clientX: Math.min(from, e.clientX) }), day_({ clientX: Math.max(from, e.clientX) })]; chosen(dragged); say('read', span(dragged.map(date)) + ': ' + money(totals(now.a, null, dragged).profit) + ' USDT'); return; }
    at = day_(e); tell(now.run); const t = near(e); over.classList.toggle('on', t !== null);
    if (t) say('read', coin(t.pair) + ' ' + t.side + ', closed ' + moment(t.closed) + ': ' + money(t.profit) + ' USDT, ended by ' + t.exit + '. Click to open it.');
  };
  over.onpointerup = (e) => { const days = dragged, was = from !== null; from = dragged = null; if (days) { at = null; choose(days); return; } const t = was && near(e); if (t) go(t); };
  over.onpointercancel = () => { from = dragged = null; chosen(); };
  over.onpointerleave = () => { if (from === null && !film) { at = null; tell(now.run); } };
  over.onkeydown = (e) => { const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (!step || !now.a.days.length) return; e.preventDefault(); uncut(); $('read').setAttribute('aria-live', 'polite'); at = (at ?? (step > 0 ? now.a.first - 1 : now.a.first + now.a.days.length)) + step * (e.shiftKey ? 30 : 1); tell(now.run); };
  over.onblur = () => { if (film) return; at = null; tell(now.run); };
}
look(); setInterval(look, 1000);
