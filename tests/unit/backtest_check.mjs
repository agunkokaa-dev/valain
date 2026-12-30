/* P10.18, P10.19: what the Backtest page works out, and what of it reaches the page: runs the scripts of backtest.html in a stand-in for the browser (browser.mjs).
   Run by test_saved.py, which gives for each of its runs the answers of the app: the job, and the saved result or why there is none. All of it is made up. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { browser } from './browser.mjs';

const [folder, tmp] = process.argv.slice(2), told = JSON.parse(readFileSync(join(tmp, 'told.json'), 'utf8')), load = (name) => import(pathToFileURL(join(folder, name)));
const { account, periods, around, cut, date, groups, joined, lanes, lucky, months, move, nearest, number, only, paid, parts, placed, scale, totals, within } = await load('account.mjs'), { count, day, money, read, span } = await load('runs.mjs');
const near = (a, b, room = 1e-9) => assert.ok(Math.abs(a - b) <= room, a + ' is not ' + b);

/* ---------- the arithmetic, against numbers worked out by hand ---------- */
/* 1,000, then 750, 2,000 and 1,700: down 25% early, and 15% in the fall that cost more USDT */
const window = (test, days, train = null) => ({ test, train, days, profit: 0 }), four = { windows: [window(['2021-01-30', '2021-02-01'], [-250, 1250, -300])] }; four.done = four.windows;
const a = account(four, 1000); assert.deepEqual([a.sums, a.falls, date(a.first), date(a.last)], [[-250, 1000, 700], [.25, 0, .15], '2021-01-30', '2021-02-01']);
const T = (opened, closed, side, buys, sells, profit) => ({ opened, closed, side, amount: 2, open_price: buys, close_price: sells, profit, pair: 'AUSDT', stop: 90, take_profit: null, exit: 'stop', flag: '' });
const some = placed([T('2021-01-30T05:00Z', '2021-01-31T00:00Z', 'long', 100, 110, 19), T('2021-01-31T05:00Z', '2021-02-02T00:00Z', 'short', 100, 110, -21.5)], four);
assert.deepEqual(some.map((t) => date(t.day)), ['2021-01-31', '2021-02-01']); // midnight belongs to the new day, but not at the very end
assert.deepEqual(some.map(move), [20, -20]);
assert.deepEqual(totals(a, some, [a.first, a.last]), { profit: 700, fall: .25, trades: 2, won: 1, costs: -2.5 });
const second = [a.first + 1, a.first + 1]; assert.deepEqual(totals(a, within(some, second), second), { profit: 1250, fall: 0, trades: 1, won: 1, costs: -1 });
assert.deepEqual(totals(a, null, [a.last, a.last]), { profit: -300, fall: .15, trades: null, won: null, costs: null });
/* The line changes its colour exactly at 0 */
const line = cut([[0, 0], [.5, 10], [1, -10]], scale([10, -10]).y); assert.deepEqual([line.plus, line.minus], ['M0.0 500.0L500.0 0.0L750.0 500.0', 'M750.0 500.0L1000.0 1000.0']);
/* Candles: eight of an hour make two of four hours, and a larger one in between stays as it is */
const hours = Array.from({ length: 8 }, (_, i) => [240 + 60 * i, 10 + i, 20 + i, 5 - i, 11 + i, 60]);
assert.deepEqual(joined(hours, 8), hours); assert.deepEqual(joined(hours, 2), [[240, 10, 23, 2, 14, 240], [480, 14, 27, -2, 18, 240]]); assert.deepEqual(joined([[0, 1, 2, 0, 1, 1440], ...hours.map(([t, ...r]) => [t + 1200, ...r])], 5).map((c) => [c[0], c[5]]), [[0, 1440], [1440, 480]]);
const far = around(hours, { ...some[0], opened: '1970-01-01T05:00Z', closed: '1970-01-01T09:00Z', open_price: 12, close_price: 15, stop: -500 }); assert.deepEqual([far.stop, far.far, far.entry[0], far.exit[0]], [null, 'below', .125, .625]); assert.deepEqual([far.up[0].split('M').length - 1, ...far.down], [8, '', '']); // all of them rose
assert.ok(around(hours, { ...some[0], stop: 0 }).stop > .5);
assert.equal(nearest([{ t: 1, x: .5, y: .5 }], 531, 100, 1000, 200), null); assert.equal(nearest([{ t: 1, x: .5, y: .5 }, { t: 2, x: .52, y: .5 }], 511, 100, 1000, 200), 2);
/* Where the money came from: worked out by hand, and each group adds up */
const five = [['SOLUSDT', 'long', 'stop', 4, -5], ['SOLUSDT', 'short', 'exit rule', 4.5, 9], ['BTCUSDT', 'long', 'stop', 24, 2.5], ['BTCUSDT', 'long', 'exit rule', 169, 1], ['SOLUSDT', 'long', 'stop', 168, 0]].map(([pair, side, exit, h, profit]) => ({ ...T('2021-01-01T00:00Z', new Date(Date.UTC(2021, 0, 1) + h * 36e5).toISOString(), side, 100, 103, profit), pair, exit }));
assert.deepEqual(['Coin', 'Side', 'How it ended', 'How long it was held'].map((by) => parts(five, by)), [[['SOL', 4, 3, 1], ['BTC', 3.5, 2, 2]], [['short', 9, 1, 1], ['long', -1.5, 4, 2]], [['exit rule', 10, 2, 2], ['stop', -2.5, 3, 1]], [['Up to 4 hours', -5, 1, 0], ['4 to 24 hours', 11.5, 2, 2], ['1 to 7 days', 0, 1, 0], ['More than 7 days', 1, 1, 1]]]);
/* Without the best 1, 2, …: 7.5, less 9, 2.5, 1, 0 and -5. Five trades end at the fifth, twelve after ten. */
assert.deepEqual([lucky(five), lucky(five, 2), lucky([])], [[7.5, -1.5, -4, -5, -5, 0], [7.5, -1.5, -4], [0]]); assert.deepEqual(lucky(Array.from({ length: 12 }, (_, i) => ({ profit: i }))), [66, 55, 45, 36, 28, 21, 15, 10, 6, 3, 1]);
/* Costs: a long trade of 2 pieces from 100 to 103 moved by 6, a short one by -6. In a verdict each cost is known, and liquidation only stands there if there was one. */
assert.deepEqual(paid(five.slice(0, 2)), [['Price move', 0], ['All costs', 4]]); const cost = { before: 6, fees: 1, funding: -.5, impact: .25, liquidation: 0 };
assert.deepEqual(paid([{ ...five[0], costs: cost }, { ...five[2], costs: { ...cost, liquidation: 2 } }]), [['Price move', 12], ['Fees', -2], ['Funding', -1], ['Market impact', -.5], ['Liquidation', 2]]); assert.deepEqual(paid([{ ...five[0], costs: cost }]).map(([name]) => name), ['Price move', 'Fees', 'Funding', 'Market impact']); assert.deepEqual(paid([{ ...five[0], costs: cost }, five[2]]).map(([name]) => name), ['Price move', 'All costs']); assert.deepEqual(paid([]), [['Price move', 0], ['All costs', 0]]);
/* Only some trades: the account moves when one closes, and how far it fell isn't known */
{ const one = only(a, some.slice(0, 1)); assert.deepEqual([one.sums, one.falls, one.first, one.last], [[0, 19, 19], null, a.first, a.last]); assert.deepEqual(totals(one, some.slice(0, 1), [a.first, a.last]), { profit: 19, fall: null, trades: 1, won: 1, costs: -1 }); assert.equal(lanes(one, [], .1).line.plus, 'M0.0 500.0L333.3 500.0L333.3 500.0L666.7 500.0L666.7 25.0L1000.0 25.0L1000.0 25.0'.replaceAll('500.0', (lanes(one, [], .1).money.y(0) * 1000).toFixed(1)).replaceAll('25.0', (lanes(one, [], .1).money.y(19) * 1000).toFixed(1))); }
/* The starting months: the same count and the same quickest one as the table of the core, at every limit */
let hits = 0;
for (const { first, last, days, wallet, watched, survival } of told.lived) {
  const it = account({ windows: [{ test: [first, last], days, profit: 0 }], done: [{ days }] }, wallet), found = [];
  for (let limit = 2; limit <= 40; limit += 1) { const all = months(it, wallet, limit / 100, watched), hit = all.filter((m) => m.hit !== null); hits += hit.length; if (all.length) found.push({ limit, hit: hit.length, quickest: hit.length ? Math.min(...hit.map((m) => m.hit)) : null }); assert.equal(all.length, survival.starts); assert.ok(all.every((m, i) => i === 0 ? m.day === first : m.day.endsWith('-01'))); }
  assert.deepEqual(found, survival.limits);
}
assert.ok(hits > 100 && told.lived.at(-1).survival.starts === 0 && told.lived[3].survival.limits[8].hit > 0 && told.lived[3].survival.limits[9].hit === 0);
/* Each run is in one group, and none is lost */
const kinds = [{ number: 9, error: 'x' }, { number: 8, state: 'running', kind: 'verdict' }, { number: 7, exam: 1, state: 'done' }, { number: 6, kind: 'backtest', strategy: 'random_07', state: 'done' }, { number: 5, kind: 'backtest', strategy: 'random_07x', state: 'failed' }, { number: 4, kind: 'verdict', strategy: 'v', state: 'done' }, { number: 3, kind: 'hyperopt', strategy: 'h', state: 'stopped' }, { number: 2, kind: 'backtest', strategy: 'random_07', made_up: true, state: 'done' }];
assert.deepEqual(groups(kinds).map(([name, runs]) => [name, runs.map((r) => r.number)]), [['Going on now', [8]], ['Verdicts', [4]], ['Searches for values', [3]], ['Backtests', [5, 2]], ['Random rules (P7.12)', [6]], ['Exams', [7]], ['Can’t be read', [9]]]);

/* ---------- the page ---------- */
const wait = setTimeout, { $, seen, asked, saved, state, start, said, page } = browser(folder, 'backtest.html', tmp, '#' + told.backtest.job.number);
const rest = () => new Promise((r) => wait(r, 2)), tick = async (n = 5) => { for (let i = 0; i < n; i += 1) { for (const t of [...state.ticks]) t(); await rest(); } }; // five seconds of the page's clock
const bars = (t, i) => { const at = Date.parse(t.opened) / 6e4 - 120, up = 1 + i / 1000; return { digits: 2, candles: hours.map(([, ...c], k) => [at + 60 * k, ...c.slice(0, 4).map((v) => t.open_price * up * (1 + v / 1e4)), 60]) }; }, { backtest, search, judged } = told, runs = [judged, search, backtest];
const answers = (more = {}) => ({ '/api/backup': { folder: '', logs: [], problems: [] }, '/api/jobs': { jobs: runs.map((r) => { const { steps, ...j } = r.job; return j; }) }, ...Object.fromEntries(runs.flatMap((r) => [['/api/jobs/' + r.job.number + '?after=0', r.job], ['/api/runs/' + r.job.number, r.result]])), ...Object.fromEntries(runs.flatMap((r) => (r.result.trades ?? []).map((t, i) => ['/api/runs/' + r.job.number + '/candles?trade=' + i, bars(t, i)]))), ...more });
/* Opens a run that nobody has seen yet: `job` with a number of its own */
let next = 100; const open = async (job, result = { error: 'run 9 saved no trades' }, more = {}) => { const n = next += 1, mine = { ...job, number: n }; state.answers = answers({ ['/api/jobs/' + n + '?after=0']: mine, ['/api/runs/' + n]: result, ['/api/jobs']: { jobs: [mine] }, ...Object.fromEntries((result.trades ?? []).map((t, i) => ['/api/runs/' + n + '/candles?trade=' + i, bars(t, i)])), ...more }); location.hash = String(n); await rest(); await tick(); return n; };
const figures = () => Object.fromEntries($('sums').children.map((row) => [row.children[0].textContent, row.children[1].children[0]])), shown = () => ['answer', 'figures', 'picture', 'trade', 'living', 'from', 'yard', 'ends', 'all', 'terminal', 'stopping', 'playing', 'hiding', 'made'].filter(seen), whole_ = ['answer', 'figures', 'picture', 'trade', 'living', 'from', 'ends', 'all', 'terminal', 'made'];
const row = (id, name) => $(id).children.find((r) => r.children[0].textContent === name)?.children[1].textContent;
state.answers = answers(); start(); await rest(); await tick();

/* A backtest: the numbers are those of its saved result */
const day_ = (t) => t.closed.slice(0, 10), check = (run, sel = null) => {
  const { job, result } = run, end = job.steps.at(-1), all = end.costs[1], mine = sel ? result.trades.filter((t) => day_(t) >= sel[0] && day_(t) <= sel[1]) : result.trades, f = figures(), won = mine.filter((t) => t.profit > 0).length;
  if (!sel) assert.deepEqual([f['After real costs'], f.Trades, f['Largest fall'], f['Just holding']], [money(all.profit), count(all.trades), (end.honest.worst_fall_share * 100).toFixed(2) + '%', money(end.honest.holding)]);
  assert.deepEqual([f.Trades, f.Won], [count(mine.length), (won / mine.length * 100).toFixed(0) + '%']); assert.equal(f.Costs, money(mine.reduce((s, t) => s + t.profit - move(t), 0)));
};
assert.equal(said('problem'), ''); assert.ok(backtest.job.steps.at(-1).honest.worst_fall_share > .01); check(backtest);
assert.deepEqual(shown(), whole_); assert.equal(said('word'), backtest.job.steps.at(-1).costs[1].profit > 0 ? 'Earned, but on days you know' : 'Lost money after costs');
assert.ok(said('words').includes('simply holding the coins')); assert.ok(!seen('wins') && said('about').includes('a backtest on made-up data'));
/* Each run is in the list with its name, and the buttons go to the one before and after */
assert.deepEqual($('which').children.map((g) => [g.label, g.children.map((o) => o.textContent)]), [['Verdicts', ['3. made_up, idea 7, made-up data']], ['Searches for values', ['2. made_up, idea 7, made-up data']], ['Backtests', ['1. made_up, idea 7, made-up data']]]);
assert.deepEqual([$('older').disabled, $('newer').disabled], [true, false]); $('newer').onclick(); await rest(); await tick(); assert.equal(location.hash, '#2');

/* A search has no account and names no best */
assert.deepEqual([shown(), said('word')], [['answer', 'terminal', 'made'], 'The search is finished']); assert.ok(said('reason').startsWith('8 combinations tried') && said('reason').includes('None is called the best')); assert.ok(!asked.some(([url]) => url === '/api/runs/2'));

/* A practice verdict: its title is PRACTICE, with the saved sentence and the three scores of its report */
$('newer').onclick(); await rest(); await tick(); const end = judged.job.steps.at(-1); check(judged);
assert.deepEqual([said('word'), said('reason'), $('scores').children.length], [end.answer, end.reason, 3]); assert.equal(end.answer, 'PRACTICE');
judged.result.scores.forEach((s, i) => { const bar = $('scores').children[i]; assert.ok(bar.textContent.includes(s.name) && bar.textContent.includes(s.result) && bar.textContent.includes(s.needed)); assert.deepEqual([bar.className, ...bar.children[2].children.map((c) => c.style.width ?? c.style.left)], [s.met ? 'meter' : 'meter miss', (Math.min(1, s.score) * 100).toFixed(2) + '%', (s.limit * 100).toFixed(2) + '%']); });
const tests = judged.job.steps.find((s) => s.event === 'plan').windows, results = judged.job.steps.filter((s) => s.event === 'tested');
/* What costs did: the parts are those of the report, and add up to the result. Double fees come from the run at double fees. */
const bar = (r) => [r.children[0].textContent, r.children[1].textContent], sum = (list, f) => list.reduce((s, v) => s + f(v), 0), of = (f) => sum(judged.result.trades, (t) => f(t.costs));
judged.result.trades.forEach((t) => near(move(t), t.costs.before)); assert.deepEqual($('costs').children.map(bar), [['Price move', money(of((c) => c.before))], ['Fees', money(-of((c) => c.fees))], ['Funding', money(of((c) => c.funding))], ['Market impact', money(-of((c) => c.impact))], ['After real costs', money(end.costs[1].profit)]]);
near(of((c) => c.before - c.fees + c.funding - c.impact + c.liquidation), end.costs[1].profit, 1e-6); assert.equal(said('double'), 'At double fees: ' + money(end.costs[2].profit) + ' USDT, from a run of its own.');
/* The lucky trades */
{ const best = judged.result.trades.map((t) => t.profit).sort((x, y) => y - x); assert.deepEqual($('lucky').children.map((r) => r.children[1].textContent), Array.from({ length: 11 }, (_, i) => money(sum(best.slice(i), (v) => v)))); assert.ok(said('lucky-said').startsWith('Not on its best 10 alone')); }
/* Where the money came from: each group adds up to the result, and a press shows only its trades, everywhere */
const from = () => $('froms').children.map((g) => [g.children[0].textContent, g.children.slice(1)]), group = (name) => from().find(([by]) => by === name)[1], press_ = (by, name) => group(by).find((b) => b.children[0].textContent === name).onclick();
assert.deepEqual(from().map(([by]) => by), ['Coin', 'Side', 'How it ended', 'How long it was held']);
const adds = (mine) => { for (const [by, rows] of from()) { const own = parts(mine, by); assert.deepEqual(rows.map((r) => [...bar(r), r.children[3].textContent]), own.map(([n, v, k, w]) => [n, money(v), k + (k === 1 ? ' trade, ' : ' trades, ') + w + ' won'])); near(sum(own, ([, v]) => v), sum(mine, (t) => t.profit), 1e-9); assert.equal(sum(own, ([, , k]) => k), mine.length); } };
adds(judged.result.trades);
for (const [by, rows] of from()) for (const name of rows.map((b) => b.children[0].textContent)) {
  press_(by, name); const mine = judged.result.trades.filter((t) => ({ Coin: t.pair.replace('USDT', ''), Side: t.side, 'How it ended': t.exit })[by] === name || by === 'How long it was held'), f = figures();
  assert.deepEqual([f['After real costs'], f.Trades, f['Just holding'], f['Largest fall'], f.Costs], [money(sum(mine, (t) => t.profit)), count(mine.length), '–', '–', money(sum(mine, (t) => t.profit - move(t)))]); assert.ok(said('scope').startsWith('Only ' + name + ': ') && seen('every'));
  assert.deepEqual([said('falls'), said('which-trade').split(' of ')[1], $('wins').children.map((w) => w.className).join(), seen('key')], ['Not known for some trades only', count(mine.length), 'done,done', false]); assert.ok(said('account-name').startsWith('These trades') && said('double').startsWith('At double fees: known for all days and trades together only.'));
  assert.ok($('wins').children.every((w) => !w.kept['aria-label'].includes('USDT'))); assert.deepEqual(group(by).filter((b) => b.kept['aria-pressed'] === 'true').map((b) => b.children[0].textContent), [name]); adds(judged.result.trades); // all groups stay, to choose another
  $('wins').children[0].onclick(); const early = mine.filter((t) => day_(t) <= tests[0].test[1]); assert.deepEqual([figures()['After real costs'], figures().Trades], [money(sum(early, (t) => t.profit)), count(early.length)]); assert.ok(!said('read').includes('USDT') && !seen('differ')); $('over').onpointerleave(); $('over').onkeydown({ key: 'ArrowRight', preventDefault() {} }); assert.equal(said('read'), day(tests[0].test[0]) + ': these trades had made ' + money(sum(mine.filter((t) => day_(t) === tests[0].test[0]), (t) => t.profit)) + ' USDT by then.'); $('over').onblur(); $('periods').children[0].onclick(); $('every').onclick(); check(judged); assert.ok(!seen('every'));
}
/* Each bar is as long as its amount, on one scale for its group, and starts at 0 */
for (const rows of [group('Side'), $('costs').children]) { const v = rows.map((r) => Number.parseFloat(bar(r)[1].replace('−', '-').replaceAll(',', ''))), low = Math.min(0, ...v), wide = Math.max(0, ...v) - low; rows.forEach((r, i) => { const b = r.children[2].children[0]; assert.equal(b.className, v[i] > 0 ? 'won' : 'lost'); near(Number.parseFloat(b.style.width), Math.abs(v[i]) / wide * 100, .1); near(Number.parseFloat(b.style.left), (Math.min(0, v[i]) - low) / wide * 100, .1); }); }
/* In a period the groups are those of its trades */
$('wins').children[1].onclick(); { const late = judged.result.trades.filter((t) => day_(t) >= tests[1].test[0]); adds(late); assert.equal(bar($('costs').children.at(-1))[1], money(sum(late, (t) => t.profit))); assert.ok(said('double').includes('together only')); } $('periods').children[0].onclick();
/* A test window and a year are buttons: the numbers follow, and nothing is shown that isn't known */
assert.equal($('wins').children.length, tests.length);
tests.forEach((w, i) => {
  $('wins').children[i].onclick(); check(judged, w.test); assert.equal(figures()['After real costs'], money(results[i].profit)); assert.equal(figures()['Just holding'], '–');
  assert.equal(said('scope'), span(w.test)); assert.ok(seen('differ') && said('read').startsWith('Window ' + (i + 1) + ': tuned on ')); $('wins').children[i].onclick(); assert.ok(!seen('differ'));
});
const year = tests[0].test[0].slice(0, 4); $('periods').children.find((b) => b.textContent === year).onclick(); check(judged, [year + '-01-01', year + '-12-31']); $('periods').children[0].onclick(); check(judged);
/* A trade: what it paid is what the report says, and the buttons go through all of them */
/* Its candles are its own, with the entry and the exit at their places, and the ring is around its own spot */
const path = (box, cls) => $(box).all().filter((p) => p.className === cls || p.kept.class === cls).map((p) => p.kept.d ?? [p.style.left, p.style.top]), whole = { ...account(read(judged.job, judged.job.steps), judged.job.wallet) };
const inPlace = (t, i) => {
  const c = around(joined(bars(t, i).candles), t), pc = (v) => (v * 100).toFixed(2) + '%', m = lanes(whole, placed(judged.result.trades, read(judged.job, judged.job.steps)), .1).spots[i], ring = $('closed').querySelector('.ring');
  assert.deepEqual([path('candles', 'up'), path('candles', 'down full')], [[c.up[0]].filter(Boolean), [c.down[1]].filter(Boolean)]); assert.deepEqual([path('candles', 'in'), path('candles', 'out')], [[c.entry.map(pc)], [c.exit.map(pc)]]); assert.deepEqual([ring.hidden, ring.style.left, ring.style.top], [false, pc(m.x), pc(m.y)]);
};
const trades = judged.result.trades; for (let i = trades.length - 1; i >= 0; i -= 1) {
  const t = trades[i]; await rest(); assert.deepEqual([said('which-trade'), said('earned'), row('facts', 'Fees'), row('facts', 'Funding'), row('facts', 'Market impact')], [count(i + 1) + ' of ' + count(trades.length), money(t.profit) + ' USDT', money(-t.costs.fees), money(t.costs.funding), money(-t.costs.impact)]); assert.equal($('last').disabled, i === 0);
  assert.deepEqual([row('facts', 'Stop'), ...$('facts').children.filter((r) => r.children[0].textContent === 'at').map((r) => r.children[1].textContent)], [t.stop, t.open_price, t.close_price].map((v) => v.toLocaleString('en-US', { maximumSignificantDigits: 10 }))); inPlace(t, i);
  if (i) $('last').onclick();
}
/* The candles are the ones that the app sent. If their page is gone, the trade is told without them. */
assert.equal(said('candle').startsWith('One candle: 1 hour.'), true); const places = $('candles').children[0].children.map((p) => p.kept.d.split('M').length - 1); assert.equal(places.reduce((a, b) => a + b, 0), 2 * hours.length);
await open(judged.job, judged.result, Object.fromEntries(trades.map((_, i) => ['/api/runs/' + (next + 1) + '/candles?trade=' + i, { error: 'the saved page with the candles is gone' }])));
assert.deepEqual([seen('trade'), said('candle'), said('earned')], [true, 'The candles of this trade can’t be shown: the saved page with the candles is gone.', money(trades.at(-1).profit) + ' USDT']);

/* Dragging chooses the same days as the picture shows, and Escape is not needed: the button brings all back. The keys read a day. */
const first = tests[0].test[0], last = tests.at(-1).test[1], long = number(last) - number(first) + 1, at = (d) => (number(d) - number(first) + .5) / long * 1000, e = (clientX, clientY = 10) => ({ clientX, clientY, pointerId: 1, button: 0, buttons: 1 }), third = date(number(first) + 3), tenth = date(number(first) + 10);
$('over').onpointerdown(e(at(tenth))); $('over').onpointermove(e(at(third))); $('over').onpointerup(e(at(third))); assert.equal(said('scope'), span([third, tenth])); check(judged, [third, tenth]);
const pct = (v) => (v * 100).toFixed(2) + '%'; assert.deepEqual([$('before').style.width, $('after').style.width], [pct(3 / long), pct(1 - 11 / long)]);
/* In a period only its own trades can be opened, by the mouse too. Another button, or a mouse that comes back without a pressed one, does nothing. */
{ const l = lanes(whole, placed(trades, read(judged.job, judged.job.steps)), .1), outside = l.spots.at(-1), there = e(outside.x * 1000, outside.y * 300), now_ = said('earned'); $('over').onpointermove(there); assert.ok(!said('read').includes('Click')); $('over').onpointerdown(there); $('over').onpointerup(there); assert.equal(said('earned'), now_); assert.ok(l.spots.some((s) => s.t.day >= number(third) && s.t.day <= number(tenth) && money(s.t.profit) + ' USDT' === now_)); }
$('over').onpointerdown({ ...e(at(first)), button: 2 }); $('over').onpointermove(e(at(tenth))); $('over').onpointerup(e(at(tenth))); assert.equal(said('scope'), span([third, tenth]));
$('over').onpointerdown(e(at(first))); $('over').onpointermove({ ...e(at(third)), buttons: 0 }); $('over').onpointermove({ ...e(at(tenth)), buttons: 0 }); assert.ok(said('read').startsWith(day(tenth) + ': account ')); $('over').onpointerup(e(at(tenth))); assert.equal(said('scope'), span([third, tenth])); $('periods').children[0].onclick();
$('over').onpointerleave(); $('over').onkeydown({ key: 'ArrowRight', preventDefault() {} }); assert.equal(said('read'), day(first) + ': account ' + money(whole.sums[0]) + ' USDT, ' + (whole.falls[0] * 100).toFixed(2) + '% below its highest balance.'); assert.deepEqual([seen('cross'), $('cross').style.left], [true, pct(1 / long)]);
for (let i = 1; i < long; i += 1) { $('over').onkeydown({ key: 'ArrowRight', preventDefault() {} }); assert.equal(said('read'), day(date(whole.first + i)) + ': account ' + money(whole.sums[i]) + ' USDT, ' + (whole.falls[i] * 100).toFixed(2) + '% below its highest balance.'); } $('over').onblur(); assert.ok(!seen('cross'));
/* The limit stays in this browser, and changes no number of the run */
const orange = () => Number.parseFloat($('falls').querySelector('.mine').style.top) / 100, deepest = () => { const m = $('falls').children.filter((c) => c.className === 'mark').at(-1); return -Number.parseFloat(m.textContent.replace('−', '-')) / Number.parseFloat(m.style.top); };
const before = asked.length, was = said('sums'); $('loss').value = '25'; $('loss').oninput(); near(orange() * deepest() * 100, 25, .01); assert.deepEqual([[...saved], said('share'), said('sums'), asked.length], [[['valain-loss', '25']], '25%', was, before]); assert.deepEqual([$('loss').kept.min, $('loss').kept.max], ['2', '40']);

/* About the human only (P9.6): the answer, the bar, the sentence and the boxes, at every place of the slider. The run fell 25% early, and 15% in the fall that cost more USDT. */
{
  const long_ = told.lived[0], total_ = long_.days.reduce((s, v) => s + v, 0), survival = { ...long_.survival, watched: long_.watched, tested: long_.days.length, wallet: long_.wallet }, last_ = { event: 'end', state: 'done', saved: 'x', costs: ['a', 'b', 'c'].map((name) => ({ name, profit: total_, trades: 0 })), honest: { fall_share: .15, worst_fall_share: .25, holding: 1, survival } };
  const deep = { ...backtest.job, wallet: long_.wallet, days: [long_.first, long_.last], steps: [{ event: 'tested', window: 1, trades: 0, profit: total_, days: long_.days }, last_] }, none = { trades: [T('2021-01-30T05:00Z', '2021-01-31T00:00Z', 'long', 100, 110, 19), T('2021-01-30T05:00Z', '2021-02-01T00:00Z', 'short', 100, 110, -19)], scores: null, words: [] }, put_ = (id, v) => { $(id).value = String(v); $(id).oninput(); }; put_('loss', 20); await open(deep, none);
  assert.deepEqual([$('loss').kept.min, $('loss').kept.max, $('loss').kept.type, $('loss').kept.step].map(String), [String(survival.limits[0].limit), String(survival.limits.at(-1).limit), 'range', '1']); assert.equal(said('could'), `No. Over all ${count(survival.tested)} tested days it hit your limit`); const count_ = () => asked.filter(([url]) => !url.includes('/candles')).length, asked_ = count_(); let orange_ = 0;
  for (const { limit, hit, quickest } of survival.limits) {
    put_('loss', limit); assert.deepEqual([said('share'), said('could').split('.')[0], $('fall').children[0].className], [limit + '%', limit <= 25 ? 'No' : 'Yes', limit <= 25 ? 'over' : '']);
    assert.deepEqual(said('starts').replace('none', '0').match(/\d+/g).map(Number), [survival.starts, hit, limit, survival.watched, ...(hit ? [quickest] : [])]);
    const boxes = $('months').children.filter((b) => b.tag === 'span'), red = boxes.filter((b) => b.className === 'hit'); orange_ += red.length; assert.deepEqual([boxes.length, red.length], [survival.starts, hit]); assert.deepEqual(red.length ? Math.min(...red.map((b) => Number.parseInt(b.children[1].textContent, 10))) : null, quickest);
  }
  assert.ok(orange_ > 100 && survival.starts > 30); assert.deepEqual($('months').children.slice(0, 5).map((b) => b.tag === 'em' ? b.textContent : [b.children[0].textContent, b.style.gridColumnStart]), ['2020', ['Dec', '13'], '2021', ['Jan', '2'], ['Feb', '3']]);
  put_('loss', 10); const all_ = said('months'); press_('Side', 'long'); assert.deepEqual([said('months'), all_.includes('days'), seen('living')], [all_, true, true]); $('every').onclick();
  put_('loss', 30); put_('budget', 5432); assert.equal(said('worst'), 'At its worst, 5,432 USDT would have lost 1,358 USDT. Your limit is 1,629 USDT.'); assert.deepEqual([seen('fall'), seen('fresh'), $('fall').children[0].style.width, $('fall').children[1].style.left], [true, true, '62.50%', '75.00%']); assert.deepEqual([count_(), ...saved], [asked_, ['valain-loss', '30'], ['valain-budget', '5432']]);
  /* A result without these numbers gets no answer, no bar, no sentence and no box */
  delete last_.honest.worst_fall_share; delete last_.honest.survival; await open(deep, none); assert.deepEqual([seen('living'), said('could'), said('starts'), seen('fall'), seen('bar'), seen('fresh'), said('months')], [true, 'Not known', '', false, false, false, '']);
}
/* P10.29: the days in another order. The sentence, the bars and the lines say the same at every place of the slider. Nothing is asked for, and what is chosen above changes nothing. */
{
  const { DRAWN, MANY, deep, hit, mixed } = await load('orders.mjs'), own = [...state.ticks], coming = () => state.ticks.filter((t) => !own.includes(t)), put_ = (id, v) => { $(id).value = String(v); $(id).oninput(); }, part_ = (box, cls) => box.all().find((c) => c.tag === 'path' && c.kept.class === cls)?.kept.d ?? '', drawn = (cls) => part_($('orders'), cls).split('M').length - 1, depths = () => $('depths').children.map((row) => row.children[1].children[0]);
  const make_ = ({ first, last, days, wallet }, more = {}) => { const total = sum(days, (v) => v); return { ...backtest.job, wallet, days: [first, last], steps: [{ event: 'tested', window: 1, trades: 0, profit: total, days }, { event: 'end', state: 'done', saved: 'x', costs: ['a', 'b', 'c'].map((name) => ({ name, profit: total, trades: 0 })), honest: null }], ...more }; };
  const long = told.lived[1], none = { error: 'none' }, { falls } = mixed(long.days, long.wallet, 1), asks = () => asked.filter(([url]) => url !== '/api/jobs').length;
  await open(make_(long), none); put_('budget', 1000); const before = asks(); assert.ok(seen('order') && seen('mixed') && seen('past') && said('order-said').includes(count(long.days.length) + ' days are mixed again, 500 times, in pieces of 10 days'));
  for (let limit = 2; limit <= 40; limit += 1) {
    put_('loss', limit); const n = falls.filter((v) => hit(v, limit / 100)).length, past = falls.slice(0, DRAWN).filter((v) => hit(v, limit / 100)).length;
    assert.equal(said('past'), (n || 'None') + ' of 500 mixed accounts hit your limit of ' + limit + '%'); assert.deepEqual([drawn('past'), drawn('calm'), drawn('real'), drawn('newest')], [past, DRAWN - past, 1, 0]); near(Number.parseFloat($('deepest').querySelector('.bear').style.left), 100 * limit / 41, .01);
    assert.ok($('deepest').all().some((c) => c.kept['aria-label'] === `Their largest falls: ${n} at ${limit}% or more, ${MANY - n} at less`));
  }
  const { middle, bad } = deep(falls), real = Math.max(...account({ windows: [window([long.first, long.last], long.days)], done: [window([long.first, long.last], long.days)] }, long.wallet).falls); assert.deepEqual(depths(), [(real * 100).toFixed(2) + '%', Math.round(middle * 100) + '%', Math.round(bad * 100) + '%', count(10 * Math.round(100 * bad))]);
  assert.equal((real * 100).toFixed(2) + '%', figures()['Largest fall']); assert.equal(asks(), before); // the same fall as above, and the app wasn't asked for anything
  /* One by one: more and more of them, until all are there again. The slider works meanwhile, and a second press shows all. */
  put_('loss', 20); const whole = said('past'), counts = []; $('come').onclick(); assert.deepEqual([coming().length, said('come'), drawn('newest'), drawn('past') + drawn('calm')], [1, 'Stop', 1, 1]);
  while (coming().length) { coming()[0](); counts.push(Number(said('past').match(/of (\d+) mixed/)[1])); if (counts.length === 40) { put_('loss', 21); assert.ok(coming().length && said('past').endsWith('21%')); put_('loss', 20); } }
  assert.ok(counts.length === 160 && counts.every((v, i) => !i || v >= counts[i - 1]) && counts.at(-1) === MANY); assert.deepEqual([said('past'), said('come'), drawn('newest')], [whole, 'Watch them one by one', 0]);
  $('come').onclick(); coming()[0](); $('come').onclick(); assert.deepEqual([coming().length, said('past')], [0, whole]);
  /* Mixed again it is another mix, and a run that is opened anew starts with the first one */
  $('remix').onclick(); const second = mixed(long.days, long.wallet, 2).falls.filter((v) => hit(v, .2)).length; assert.ok(said('past').startsWith(second + ' of 500')); $('come').onclick(); $('remix').onclick(); assert.equal(coming().length, 0); $('come').onclick(); await open(make_(long), none); assert.deepEqual([coming().length, said('past')], [0, whole]);
  /* Too few days, a run that didn't end well, one with a missing step, and one that is played again: no accounts */
  await open(make_(told.lived.at(-1)), none); assert.deepEqual([seen('order'), seen('mixed'), said('order-said')], [true, false, 'With fewer than 180 tested days there is too little to mix.']); await open(make_(told.lived.at(-2)), none); assert.ok(seen('mixed') && said('past').startsWith('None of 500'));
  await open(make_(long, { state: 'stopped' }), none); assert.ok(seen('living') && !seen('order')); const gap = make_(long); Object.assign(gap.steps[1], { honest: { fall_share: .1 } }).costs[1].profit += 5; await open(gap, none); assert.ok(seen('living') && !seen('order'));
  await open(judged.job, judged.result); $('watch').onclick(); assert.ok(!seen('order')); $('result').onclick(); assert.ok(seen('order')); put_('loss', 30); put_('budget', 5432);
}
/* On how many trades it hangs, in words. What was chosen for one run isn't kept for the next one, nor for a replay. */
for (const [profits, says] of [[[5, 1, -2], 'Yes, on one of 3: without its best trade nothing would be left.'], [[5, 4, -3], 'Yes, on 2 of 3: without its best 2 trades nothing would be left.'], [[-5, 3, 2], 'These trades earned nothing, also with the best ones.'], [[0.1, 0.7, 0.2], 'Yes, on 3 of 3: without its best 3 trades nothing would be left.']]) { await open(backtest.job, { ...backtest.result, trades: backtest.result.trades.slice(0, 3).map((t, i) => ({ ...t, profit: profits[i] })) }); assert.equal(said('lucky-said'), says); press_('Side', 'long'); assert.ok(seen('every')); }
await open(judged.job, judged.result); assert.ok(!seen('every')); check(judged); press_('Side', 'short'); $('watch').onclick(); $('slider').oninput({ target: { value: String(judged.job.steps.length) } }); assert.ok(seen('scope') && !seen('every') && said('scope').startsWith('So far')); assert.deepEqual([seen('own'), seen('loss'), said('could'), seen('other'), seen('fall')], [true, true, 'Not known yet', false, false]); $('result').onclick(); check(judged);
/* The sentence about the orange line only stands where there is one, and the picture says whose account it is */
{ const drawn = () => $('account').all().map((c) => c.kept['aria-label'] ?? '').join(''); assert.ok(seen('own') && drawn().startsWith('The account after')); press_('Side', 'short'); assert.ok(!seen('own') && seen('loss') && drawn().startsWith('These trades after')); $('every').onclick(); }

/* The yardstick (P10.21): a backtest on the coins, days, candles and money of the check stands among the 88 dots, at its own place. Any other run gets none: `shown` above names no `yard`. */
{
  const fair = { ...backtest.job, made_up: false, pairs: ['BTCUSDT', 'SOLUSDT', 'SXPUSDT'], days: ['2021-01-01', '2023-12-31'], timeframe: '1h', wallet: 10000, stake_amount: 1000, max_open_trades: 3 }, line = () => $('yard-piles').children.find((c) => c.className === 'this'), left = (e) => Number.parseFloat(e.style.left), of_ = (job) => read(job, job.steps).end.costs[1];
  await open(fair, backtest.result); const { profit, trades } = of_(fair), scale_ = $('yard-piles').children.filter((c) => c.className === 'under').map((m) => [Number(m.textContent.replace('−', '-').replaceAll(',', '')), left(m)]), [[v0, x0], [v1, x1]] = [scale_[0], scale_.at(-1)];
  assert.deepEqual([seen('yard'), said('yard-said').startsWith('On these coins and days 34 of 90 random rules earned money' + (profit > 0 ? ', too.' : '.')), said('yard-said').includes('fewer than 30'), $('yard-piles').children.find((c) => c.className === 'this-word').textContent], [true, true, trades < 30, 'This run, ' + money(profit)]); near(left(line()), x0 + (profit - v0) / (v1 - v0) * (x1 - x0), .01);
  const dots = (cls) => $('yard-piles').all().filter((p) => p.kept.class === cls).flatMap((p) => p.kept.d.split('M').slice(1)); assert.deepEqual([dots('grey').length, dots('claude').length, dots('hole').length], [88, 0, 2]); assert.ok($('yard').textContent.includes('The more ideas you try, the easier it is to be above most of them.'));
  /* A run far outside widens the scale, and few trades are named. The dots and their label say it too. Nothing of it while the run is played again. */
  { const far = structuredClone(fair), last_ = far.steps.at(-1); last_.costs[1] = { ...last_.costs[1], profit: 53336.63, trades: 29 }; await open(far, backtest.result); assert.ok(left(line()) > 60 && left(line()) < 100 && dots('grey').length === 88); assert.ok(said('yard-said').endsWith('This run has fewer than 30 trades. There, that was too few to count.')); assert.ok($('yard-piles').kept['aria-label'].startsWith('This run, +53,336.63 USDT, and 88 random rules from'));
    const y = dots('grey').map((d) => Number.parseFloat(d.split(' ')[1])); assert.ok(Math.min(...y) > 22 / 300 * 1000 && Math.max(...y) < 1000 && new Set(y).size > 5); // piled up, and the words above stay free
    $('watch').onclick(); assert.ok(!seen('yard')); $('slider').oninput({ target: { value: String(far.steps.length) } }); assert.ok(seen('playing') && !seen('yard')); }
  await open({ ...fair, strategy: 'random_13' }, backtest.result); assert.ok(said('yard-said').startsWith('This run is one of the 90 random rules.'));
  for (const other of [{ pairs: ['BTCUSDT', 'SOLUSDT'] }, { days: ['2021-01-01', '2023-12-30'] }, { timeframe: '4h' }, { wallet: 9000 }]) { await open({ ...fair, ...other }, backtest.result); assert.ok(!seen('yard') && seen('answer'), JSON.stringify(other)); }
  await open({ ...fair, state: 'failed' }, backtest.result); assert.ok(!seen('yard')); await open({ ...judged.job, ...fair, kind: 'verdict', steps: judged.job.steps }, judged.result); assert.ok(!seen('yard') && seen('answer'));
}

/* 3,500 trades are a few long paths, and a click finds the right one */
let seed = 7; const chance = () => (seed = seed * 16807 % 2147483647) / 2147483647, base = Date.parse('2021-01-01T00:00Z'), iso = (ms) => new Date(ms).toISOString().slice(0, 16) + 'Z';
const crowd = Array.from({ length: 3500 }, (_, i) => { const from = base + Math.floor(chance() * 1090 * 24) * 36e5; return T(iso(from), iso(from + (1 + Math.floor(chance() * 90)) * 36e5), i % 2 ? 'long' : 'short', 100, 101, Number((chance() * 200 - 100).toFixed(4))); }).sort((x, y) => x.opened < y.opened ? -1 : 1);
const daily = new Array(1095).fill(0); for (const t of crowd) daily[Math.min(1094, Math.floor((Date.parse(t.closed) - base) / 864e5))] += t.profit; const total = daily.reduce((s, v) => s + v, 0);
const busy = { ...backtest.job, days: ['2021-01-01', '2023-12-31'], steps: [{ event: 'say', text: 'backtest at normal' }, { event: 'tested', window: 1, trades: 3500, profit: total, days: daily }, { event: 'end', state: 'done', saved: 'x', costs: [{ name: 'a', profit: total }, { name: 'b', profit: total, trades: 3500 }, { name: 'c', profit: total }] }] };
await open(busy, { trades: crowd, scores: null, words: [] }); const parted = $('picture').all().length; assert.ok(parted < 1000 && parted > 50, parted + ' elements'); assert.equal(figures().Trades, '3,500');
const marks = $('closed').children.filter((c) => c.className === 'mark').map((m) => [Number.parseFloat(m.textContent.replace('−', '-').replace(',', '')), Number.parseFloat(m.style.top) / 100]), [[v0, y0], [v1, y1]] = [marks[0], marks.at(-1)];
const spots = crowd.map((t) => [Math.min(1, (Date.parse(t.closed) - base) / (1095 * 864e5)) * 1000, (y0 + (t.profit - v0) / (v1 - v0) * (y1 - y0)) * 300]); let clicked = 0;
for (let i = 0; i < 3500; i += 7) {
  const [x, y] = spots[i]; if (spots.some(([a, b], k) => k !== i && Math.hypot(a - x, b - y) < .4)) continue; // two that lie on each other can't be told apart by a click
  $('over').onpointerdown(e(x, y)); $('over').onpointerup(e(x, y)); clicked += 1; assert.deepEqual([$('facts').children.filter((r) => r.children[0].textContent === 'at').map((r) => r.children[1].textContent).join(), said('earned'), row('facts', 'In')], ['100,101', money(crowd[i].profit) + ' USDT', day(crowd[i].opened.slice(0, 10)) + ', ' + crowd[i].opened.slice(11, 16)]);
}
assert.ok(clicked > 300, clicked + ' trades were clicked');

/* All of them in a table, 60 at a time, made only when it is opened. A press opens the trade. */
assert.equal($('rows').children.length, 0); $('all').open = true; $('all').ontoggle(); const cells = (r) => r.children.map((c) => c.textContent); assert.deepEqual([$('rows').children.length, said('shown'), seen('more-rows')], [60, '60 of 3,500 trades', true]); $('more-rows').onclick(); assert.equal($('rows').children.length, 120);
crowd.slice(0, 120).forEach((t, i) => { const [name, in_, out, held, by, result] = cells($('rows').children[i]), h = (Date.parse(t.closed) - Date.parse(t.opened)) / 36e5; assert.deepEqual([name, in_, out, by, result], [(i + 1) + '. A ' + t.side, day(t.opened.slice(0, 10)) + ', ' + t.opened.slice(11, 16), day(t.closed.slice(0, 10)) + ', ' + t.closed.slice(11, 16), 'stop', money(t.profit)]); near(Number.parseFloat(held) * (held.includes('day') ? 24 : 1), h, 1.21); });
$('rows').children[99].children[0].children[0].onclick(); assert.equal(said('which-trade'), '100 of 3,500'); assert.equal(said('earned'), money(crowd[99].profit) + ' USDT'); $('periods').children[1].onclick(); const y21 = crowd.filter((t) => day_(t) <= '2021-12-31'); assert.deepEqual([$('rows').children.length, said('shown')], [60, '60 of ' + count(y21.length) + ' trades']); $('periods').children[0].onclick();
/* Another run has its own rows, though they have the same numbers, and starts with 60 again. The keyboard goes along: to the trade, to the rows when the button is gone, and to the figures. */
{
  const twin = crowd.map((t) => ({ ...t, profit: t.profit + 1 })); $('more-rows').onclick(); assert.equal($('rows').children.length, 120); await open(busy, { trades: twin, scores: null, words: [] }); assert.equal($('rows').children.length, 60);
  assert.deepEqual($('rows').children.map((r) => cells(r)[5]), twin.slice(0, 60).map((t) => money(t.profit))); await open(busy, { trades: crowd, scores: null, words: [] }); assert.deepEqual($('rows').children.map((r) => cells(r)[5]), crowd.slice(0, 60).map((t) => money(t.profit)));
  $('rows').children[3].children[0].children[0].onclick(); assert.ok(document.activeElement === $('trade'));
  await open(busy, { trades: crowd.slice(0, 70), scores: null, words: [] }); $('more-rows').focus(); $('more-rows').onclick(); assert.deepEqual([$('rows').children.length, document.activeElement === $('all-rows')], [70, true]);
  const bar_ = () => group('Side').find((b) => b.children[0].textContent === 'long'); bar_().focus(); bar_().onclick(); assert.ok(document.activeElement === bar_()); $('every').focus(); $('every').onclick(); assert.ok(document.activeElement === $('scope'));
}
$('all').open = false;

/* While it runs: how far it is, and no result is shown before it is there. The trades come at the end. */
const until = (event, n = 1) => { let left = n; return judged.job.steps.findIndex((s) => s.event === event && !(left -= 1)) + 1; }, part = (n, more = {}) => ({ ...judged.job, state: 'running', time: new Date().toISOString(), steps: judged.job.steps.slice(0, n), ...more });
await open(part(until('try', 3))); assert.deepEqual([said('word'), said('tried').startsWith('3 of 8 combinations tried'), $('cells').children.filter((c) => c.className === 'on').length], ['Window 1 of 2, learning', true, 3]); assert.ok(shown().includes('stopping') && !seen('trade') && !seen('ends') && said('closed').includes('when the run has ended') && figures()['After real costs'] === '–');
const n = await open(part(until('tested'))); assert.equal(figures()['After real costs'], money(results[0].profit)); assert.ok($('account').all().some((p) => p.className === 'beat'));
const told_ = () => page.all().filter((p) => { for (let q = p; q !== page; q = q.up) if (q.hidden) return false; return true; }).flatMap((p) => [...p.children.filter((c) => typeof c === 'string'), p.kept['aria-label'] ?? '', p.className]).join('|'), amount = money(results[0].profit).slice(1);
assert.ok(told_().split(amount).length > 3 && / ?(won|lost)\b/.test($('wins').children[0].className)); $('hide').checked = true; $('hide').onchange(); assert.ok(!told_().includes(amount), 'a hidden result is shown');
assert.deepEqual([$('wins').children[0].className, ...['account', 'falls', 'closed'].map((id) => $(id).all().filter((p) => p.tag === 'path').length), seen('key'), seen('trade')], ['done', 0, 0, 0, false, false]); $('over').onpointermove(e(400)); assert.equal(said('read'), ''); $('hide').checked = false; $('hide').onchange();
/* It can be stopped, after a question */
$('stop').onclick(); assert.ok(seen('sure')); $('no').onclick(); assert.ok(!seen('sure')); state.answers['/api/jobs/' + n + '/stop'] = { stopping: true }; $('stop').onclick(); await $('yes').onclick(); assert.deepEqual([asked.at(-1), said('stop'), $('stop').disabled], [['/api/jobs/' + n + '/stop', { method: 'POST' }], 'Stopping…', true]);
/* Then the rest of its steps comes, and the page changes by itself */
state.answers['/api/jobs/' + n + '?after=' + until('tested')] = { ...judged.job, number: n, time: undefined, steps: [] }; await tick(1);
const more = { ...judged.job, number: n, steps: judged.job.steps.slice(until('tested')) }; more.time = undefined;
const live = part(until('tested'), {}); const m = await open(live, judged.result); state.answers['/api/jobs/' + m + '?after=' + until('tested')] = { ...live, number: m, state: 'done', steps: judged.job.steps.slice(until('tested')) }; await tick(1); assert.deepEqual([said('word'), figures()['After real costs']], ['PRACTICE', money(end.costs[1].profit)]);

/* Played again it looks as while it ran, and then the result is back */
$('watch').onclick(); assert.ok(seen('playing') && !seen('stopping') && !seen('trade')); $('slider').oninput({ target: { value: String(until('try', 3)) } }); assert.equal(said('word'), 'Window 1 of 2, learning'); assert.ok(said('more').startsWith('A replay'));
/* A window that is chosen in the replay has no result again when it is wound back */
$('slider').oninput({ target: { value: String(judged.job.steps.length) } }); $('wins').children[1].onclick(); assert.ok(said('read').startsWith('Window 2')); $('slider').oninput({ target: { value: String(until('tested')) } }); assert.ok(!said('read').includes('0.00'), said('read')); $('periods').children[0].onclick(); $('result').onclick(); assert.equal(said('word'), 'PRACTICE'); check(judged);

/* P10.25: the account day by day, in 10 seconds. It covers what comes later, says each day as the picture does, and leaves everything as it was. */
{
  await open(backtest.job, backtest.result); assert.ok(seen('film') && !seen('again')); // a backtest has no combinations to go through
  const own = [...state.ticks], film = () => state.ticks.filter((t) => !own.includes(t)), a = account(read(backtest.job, backtest.job.steps), backtest.job.wallet), before = [figures(), $('account').all().length, said('read')], days = new Set(), covered = [];
  const line = (d) => day(date(d)) + ': account ' + money(a.sums[d - a.first]) + ' USDT, ', run = (from, to) => { let shown_ = 0; while (film().length) { const d = [...Array(to - from + 1).keys()].map((i) => from + i).find((n) => said('read').startsWith(line(n))); assert.ok(d >= from && d <= to, said('read')); days.add(d); covered.push(Number.parseFloat($('lanes').style['--cut'])); assert.equal(film().length, 1); film()[0](); shown_ += 1; } return shown_; };
  $('film').onclick(); assert.deepEqual([said('film'), $('lanes').className], ['Stop', 'lanes film']); $('over').onpointermove(e(5)); $('over').onpointerleave(); $('over').onblur(); // the mouse doesn't disturb it
  const frames = run(a.first, a.first + a.days.length - 1); assert.deepEqual([frames, Math.min(...days), Math.max(...days)], [200, a.first, a.first + a.days.length - 1]); assert.ok(covered.every((v, i) => !i || v <= covered[i - 1]) && covered[0] > 90 && covered.at(-1) === 0);
  assert.deepEqual([said('film'), $('lanes').className, figures(), $('account').all().length, said('read')], ['Watch it run again', 'lanes', ...before]);
  days.clear(); $('periods').children[1].onclick(); const [, from, to] = periods(a)[0]; $('film').onclick(); run(from, Math.min(to, a.first + a.days.length - 1)); assert.deepEqual([Math.min(...days), Math.max(...days)], [from, Math.min(to, a.first + a.days.length - 1)]); // only the chosen period
  for (const stop of [() => $('film').onclick(), () => $('periods').children[0].onclick(), () => $('over').onpointerdown(e(400)), () => $('over').onkeydown({ key: 'ArrowRight', preventDefault() {} })]) { $('film').onclick(); assert.equal(film().length, 1); stop(); assert.deepEqual([film().length, said('film'), $('lanes').className], [0, 'Watch it run again', 'lanes']); }
  $('film').onclick(); await open(part(until('tested'))); assert.deepEqual([film().length, seen('film'), $('lanes').className], [0, false, 'lanes']); // another run, and one that goes on has nothing to repeat
  await open(judged.job, judged.result); assert.ok(seen('film') && seen('again'));
}
/* Whether a run goes on now, and the way to it. It is not told while one looks at that very run. */
{
  const [on, exam] = [{ ...backtest.job, number: 900, state: 'running' }, { number: 901, state: 'running', exam: 2, strategy: 'secret' }].map(({ steps, ...j }) => j), told_now = async (first) => { await open(backtest.job, backtest.result); state.answers['/api/jobs'].jobs.unshift(...first); await tick(6); return [seen('going'), seen('see'), said('going-said')]; };
  const [there, see, idle] = await told_now([]); assert.deepEqual([there, see], [true, false]); assert.ok(idle.startsWith('Nothing is running now. While a run goes, you can watch it here live.') && idle.endsWith('Each run is a try and counts.'));
  assert.deepEqual(await told_now([exam]), [true, true, 'Exam 2 is going on now.']); assert.deepEqual(await told_now([on]), [true, true, 'Run 900, ' + on.strategy + ', is going on now.']);
  state.answers['/api/jobs/900?after=0'] = { ...on, time: new Date().toISOString(), steps: [] }; $('see').onclick(); await rest(); await tick(6); assert.deepEqual([said('title'), seen('going')], ['Live: ' + on.strategy, false]);
}

/* Failed, stopped by the human, or its program died: it says so, and what is known stays */
for (const [st, tail, word, why] of [['failed', [{ event: 'end', state: 'failed', why: 'no Docker' }], 'It failed', 'Why: no Docker. All its tries'], ['stopped', [{ event: 'end', state: 'stopped' }], 'It was stopped', 'You stopped it. All its tries'], ['stopped', [], 'It was stopped', 'The program that did it has ended. All its tries']]) {
  const job = part(until('tested'), { state: st }); job.steps = [...job.steps, ...tail]; await open(job); assert.ok(said('word') === word && said('reason').startsWith(why), said('reason')); assert.ok(!seen('stopping') && seen('picture') && !seen('trade') && seen('own') && seen('loss') && said('could') === 'Not known yet'); assert.equal(figures()['After real costs'], money(results[0].profit)); assert.equal(figures().Won, '–'); assert.ok(said('closed').includes('this run saved none'));
}
await open({ ...backtest.job, state: 'failed', steps: [{ event: 'say', text: 'checking' }, { event: 'end', state: 'failed', why: 'too few trades' }] }); assert.deepEqual([said('word'), seen('figures'), seen('picture')], ['It failed', false, false]);

/* Without its saved result the steps still give the account, and the page says what is missing */
await open(judged.job, { error: 'the saved result of run 3 is gone' }); assert.deepEqual([said('word'), figures()['After real costs'], figures().Won, seen('trade'), $('scores').children.length], ['PRACTICE', money(end.costs[1].profit), '–', false, 0]); assert.ok(said('closed').includes('the saved result of run 3 is gone') && said('words').includes('The three scores aren’t shown: the saved result of run 3 is gone.'));
assert.deepEqual([$('costs').children.map(bar), seen('luck'), seen('from'), seen('all'), said('double')], [end.costs.map((c) => [c.name, money(c.profit)]), false, false, false, '']);
assert.deepEqual($('costs').children.map((r) => r.children[0].className), ['who', 'who much', 'who']); // the result stands out, wherever it is
/* The report is gone, but the trades are there: then only the scores are missing, and each trade has one figure for all costs */
await open(judged.job, { ...judged.result, scores: null, trades: trades.map(({ costs, ...t }) => t) }); assert.ok(said('words').includes('the report of this verdict is gone') && seen('trade')); assert.deepEqual($('costs').children.map((r) => bar(r)[0]), ['Price move', 'All costs', 'After real costs']); assert.ok(said('double').endsWith(' The report with the single costs is gone, so here they are one figure.')); assert.deepEqual([row('facts', 'Fees'), row('facts', 'All costs')], [undefined, money(trades.at(-1).profit - move(trades.at(-1)))]);
/* A run from before the numbers of P9.6 has no largest fall in the report, but the days give it; what holding made isn't known */
const old = structuredClone(backtest.job); delete old.steps.at(-1).honest; await open(old, backtest.result); assert.deepEqual([seen('living'), said('could'), seen('other')], [true, 'Not known', false]); assert.deepEqual([figures()['Just holding'], figures()['Largest fall']], ['–', (backtest.job.steps.at(-1).honest.worst_fall_share * 100).toFixed(2) + '%']);
/* Steps are missing: no picture that would be wrong, but the numbers of the report */
await open({ ...judged.job, steps: judged.job.steps.filter((s) => !(s.event === 'tested' && s.window === 1)) }, judged.result); assert.deepEqual([seen('picture'), figures()['After real costs'], figures()['Largest fall']], [false, money(end.costs[1].profit), (end.honest.worst_fall_share * 100).toFixed(2) + '%']); assert.ok(said('more').startsWith('Some steps could not be written down'));
assert.deepEqual([seen('from'), seen('all'), seen('living'), seen('fresh'), said('months')], [false, false, true, false, '']); assert.ok(said('starts').endsWith('Which months they are can’t be shown: in the file of this run a step is missing.')); // no button that would do nothing

{ const job = { ...backtest.job, steps: backtest.job.steps.filter((s) => s.event !== 'tested') }; await open(job, backtest.result); assert.ok(said('word') !== 'No trade' && figures().Trades === count(backtest.result.trades.length)); }
/* A verdict that saved no page says that its scores are missing */
{ const { saved: _, ...last_ } = end; await open({ ...judged.job, steps: [...judged.job.steps.slice(0, -1), last_] }); assert.ok(said('words').includes('The three scores aren’t shown: this run saved none.')); }
/* A window without a gain or a loss is neither */
{ const flat = judged.job.steps.map((s) => s.event === 'tested' && s.window === 1 ? { ...s, profit: 0, days: s.days.map(() => 0) } : s.event === 'end' ? { ...s, costs: s.costs.map((c) => ({ ...c, profit: results[1].profit })) } : s); await open({ ...judged.job, steps: flat }, judged.result); assert.equal($('wins').children[0].className, 'done'); }
/* An answer that nobody gave is asked for again, and the page says why it waits */
{ const n = next += 1, mine = { ...judged.job, number: n }; state.answers = answers({ ['/api/jobs/' + n + '?after=0']: mine, '/api/jobs': { jobs: [mine] } }); location.hash = String(n); await rest(); await tick(); assert.ok(said('problem').includes('doesn’t answer')); state.answers['/api/runs/' + n] = judged.result; await tick(1); assert.deepEqual([said('problem'), said('title'), $('scores').children.length], ['', 'made_up', 3]); }
/* Answers that come too late are dropped: of a run, of its result, and of the candles of another trade */
{
  const [slow, quick] = [next += 1, next += 1], late = []; const fetch_ = globalThis.fetch; state.answers = answers({ '/api/jobs': { jobs: [] }, ...Object.fromEntries([[slow, judged], [quick, backtest]].flatMap(([n, r]) => [['/api/jobs/' + n + '?after=0', { ...r.job, number: n }], ['/api/runs/' + n, r.result], ...r.result.trades.map((t, i) => ['/api/runs/' + n + '/candles?trade=' + i, bars(t, i)])])) });
  for (const held of ['/api/jobs/' + slow + '?after=0', '/api/runs/' + slow]) {
    globalThis.fetch = (url, how) => url === held ? new Promise((r) => { late.push(() => r(fetch_(url, how))); }) : fetch_(url, how); location.hash = String(slow); await rest(); await tick(); assert.equal(late.length, 1); location.hash = String(quick); await rest(); late.pop()(); await rest(); assert.ok(!said('about').startsWith('Run ' + slow)); await tick(); assert.deepEqual([said('about').split(',')[0], said('word') === 'PRACTICE'], ['Run ' + quick, false]);
  }
  globalThis.fetch = fetch_; location.hash = String(slow); await rest(); await tick(); const last_ = trades.length - 1;
  globalThis.fetch = (url, how) => url.endsWith('trade=' + (last_ - 1)) ? new Promise((r) => { late.push(() => r(fetch_(url, how))); }) : fetch_(url, how); $('last').onclick(); await rest(); $('last').onclick(); await rest(); late.pop()(); await rest(); await rest(); inPlace(trades[last_ - 2], last_ - 2); globalThis.fetch = fetch_;
}
/* The keyboard stays in the page when the last run in a direction is reached */
state.answers = answers(); location.hash = '2'; await rest(); await tick(); $('older').focus(); $('older').onclick(); await rest(); await tick(); assert.deepEqual([$('older').disabled, document.activeElement === $('newer')], [true, true]);

/* An exam: its number and its window, and nobody asks for its result */
const begun = asked.length, exam = await open({ exam: 3, state: 'done', stopping: false, window: 2, of: 21, steps: [{ event: 'end', saved: 'x', costs: judged.job.steps.at(-1).costs }] }); assert.deepEqual([said('title'), said('word'), shown()], ['Exam 3', 'Window 2 of 21, finished', ['answer']]);
assert.ok(!asked.slice(begun).some(([url]) => url.startsWith('/api/runs/')), 'the result of an exam is asked for'); assert.equal($('which').children[0].children[0].textContent, exam + '. Exam 3, finished');
/* A number that isn't there, and no run at all */
state.answers = answers({ '/api/jobs/999?after=0': { error: 'there is no job 999' } }); location.hash = '999'; await rest(); await tick(); assert.deepEqual([said('problem'), shown()], ['there is no job 999', []]);
state.answers = answers({ '/api/jobs': { jobs: [] } }); location.hash = ''; await rest(); await tick(6); assert.ok(seen('none') && !seen('answer'));
/* All it ever asked for: its own addresses, and only to stop a run it sent something */
assert.ok(asked.every(([url, sent]) => /^\/api\/(backup|jobs|jobs\/\d+\?after=\d+|runs\/\d+|runs\/\d+\/candles\?trade=\d+)$/.test(url) ? sent === undefined : /^\/api\/jobs\/\d+\/stop$/.test(url)));
console.log('OK');
