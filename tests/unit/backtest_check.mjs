/* P10.18: what the Backtest page works out, and what of it reaches the page: runs the scripts of backtest.html in a stand-in for the browser (browser.mjs).
   Run by test_saved.py, which gives for each of its runs the answers of the app: the job, and the saved result or why there is none. All of it is made up. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { browser } from './browser.mjs';

const [folder, tmp] = process.argv.slice(2), told = JSON.parse(readFileSync(join(tmp, 'told.json'), 'utf8')), load = (name) => import(pathToFileURL(join(folder, name)));
const { account, around, cut, date, groups, joined, move, nearest, number, placed, scale, totals, within } = await load('account.mjs'), { count, day, money, read, span } = await load('runs.mjs');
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
const far = around(hours, { ...some[0], opened: '1970-01-01T05:00Z', closed: '1970-01-01T09:00Z', open_price: 12, close_price: 15, stop: -500 }); assert.deepEqual([far.stop, far.far, far.entry[0], far.exit[0]], [null, 'below', .125, .625]);
assert.ok(around(hours, { ...some[0], stop: 0 }).stop > .5);
assert.equal(nearest([{ t: 1, x: .5, y: .5 }], 531, 100, 1000, 200), null); assert.equal(nearest([{ t: 1, x: .5, y: .5 }, { t: 2, x: .52, y: .5 }], 511, 100, 1000, 200), 2);
/* Each run is in one group, and none is lost */
const kinds = [{ number: 9, error: 'x' }, { number: 8, state: 'running', kind: 'verdict' }, { number: 7, exam: 1, state: 'done' }, { number: 6, kind: 'backtest', strategy: 'random_07', state: 'done' }, { number: 5, kind: 'backtest', strategy: 'random_07x', state: 'failed' }, { number: 4, kind: 'verdict', strategy: 'v', state: 'done' }, { number: 3, kind: 'hyperopt', strategy: 'h', state: 'stopped' }, { number: 2, kind: 'backtest', strategy: 'random_07', made_up: true, state: 'done' }];
assert.deepEqual(groups(kinds).map(([name, runs]) => [name, runs.map((r) => r.number)]), [['Going on now', [8]], ['Verdicts', [4]], ['Searches for values', [3]], ['Backtests', [5, 2]], ['Random rules (P7.12)', [6]], ['Exams', [7]], ['Can’t be read', [9]]]);

/* ---------- the page ---------- */
const wait = setTimeout, { $, seen, asked, saved, state, start, said, page } = browser(folder, 'backtest.html', tmp, '#' + told.backtest.job.number);
const rest = () => new Promise((r) => wait(r, 2)), tick = async (n = 5) => { for (let i = 0; i < n; i += 1) { for (const t of [...state.ticks]) t(); await rest(); } }; // five seconds of the page's clock
const bars = { digits: 2, candles: hours }, { backtest, search, judged } = told, runs = [judged, search, backtest];
const answers = (more = {}) => ({ '/api/backup': { folder: '', logs: [], problems: [] }, '/api/jobs': { jobs: runs.map((r) => { const { steps, ...j } = r.job; return j; }) }, ...Object.fromEntries(runs.flatMap((r) => [['/api/jobs/' + r.job.number + '?after=0', r.job], ['/api/runs/' + r.job.number, r.result]])), ...Object.fromEntries(runs.flatMap((r) => (r.result.trades ?? []).map((t, i) => ['/api/runs/' + r.job.number + '/candles?trade=' + i, bars]))), ...more });
/* Opens a run that nobody has seen yet: `job` with a number of its own */
let next = 100; const open = async (job, result = { error: 'run 9 saved no trades' }, more = {}) => { const n = next += 1, mine = { ...job, number: n }; state.answers = answers({ ['/api/jobs/' + n + '?after=0']: mine, ['/api/runs/' + n]: result, ['/api/jobs']: { jobs: [mine] }, ...Object.fromEntries((result.trades ?? []).map((_, i) => ['/api/runs/' + n + '/candles?trade=' + i, bars])), ...more }); location.hash = String(n); await rest(); await tick(); return n; };
const figures = () => Object.fromEntries($('sums').children.map((row) => [row.children[0].textContent, row.children[1].children[0]])), parts = () => ['answer', 'figures', 'picture', 'trade', 'ends', 'terminal', 'stopping', 'playing', 'hiding', 'made'].filter(seen);
const row = (id, name) => $(id).children.find((r) => r.children[0].textContent === name)?.children[1].textContent;
state.answers = answers(); start(); await rest(); await tick();

/* A backtest: the numbers are those of its saved result */
const day_ = (t) => t.closed.slice(0, 10), check = (run, sel = null) => {
  const { job, result } = run, end = job.steps.at(-1), all = end.costs[1], mine = sel ? result.trades.filter((t) => day_(t) >= sel[0] && day_(t) <= sel[1]) : result.trades, f = figures(), won = mine.filter((t) => t.profit > 0).length;
  if (!sel) assert.deepEqual([f['After real costs'], f.Trades, f['Largest fall'], f['Just holding']], [money(all.profit), count(all.trades), (end.honest.worst_fall_share * 100).toFixed(2) + '%', money(end.honest.holding)]);
  assert.deepEqual([f.Trades, f.Won], [count(mine.length), (won / mine.length * 100).toFixed(2).replace(/\.\d+/, '') + '%']); assert.equal(f.Costs, money(mine.reduce((s, t) => s + t.profit - move(t), 0)));
};
assert.equal(said('problem'), ''); assert.ok(backtest.job.steps.at(-1).honest.worst_fall_share > .01); check(backtest);
assert.deepEqual(parts(), ['answer', 'figures', 'picture', 'trade', 'ends', 'terminal', 'made']); assert.equal(said('word'), backtest.job.steps.at(-1).costs[1].profit > 0 ? 'Earned, but on days you know' : 'Lost money after costs');
assert.ok(said('words').includes('simply holding the coins')); assert.ok(!seen('wins') && said('about').includes('a backtest on made-up data'));
/* Each run is in the list with its name, and the buttons go to the one before and after */
assert.deepEqual($('which').children.map((g) => [g.label, g.children.map((o) => o.textContent)]), [['Verdicts', ['3. made_up, idea 7, made-up data']], ['Searches for values', ['2. made_up, idea 7, made-up data']], ['Backtests', ['1. made_up, idea 7, made-up data']]]);
assert.deepEqual([$('older').disabled, $('newer').disabled], [true, false]); $('newer').onclick(); await rest(); await tick(); assert.equal(location.hash, '#2');

/* A search has no account and names no best */
assert.deepEqual([parts(), said('word')], [['answer', 'terminal', 'made'], 'The search is finished']); assert.ok(said('reason').startsWith('8 combinations tried') && said('reason').includes('None is called the best')); assert.ok(!asked.some(([url]) => url === '/api/runs/2'));

/* A practice verdict: its title is PRACTICE, with the saved sentence and the three scores of its report */
$('newer').onclick(); await rest(); await tick(); const end = judged.job.steps.at(-1); check(judged);
assert.deepEqual([said('word'), said('reason'), $('scores').children.length], [end.answer, end.reason, 3]); assert.equal(end.answer, 'PRACTICE');
judged.result.scores.forEach((s, i) => { const bar = $('scores').children[i]; assert.ok(bar.textContent.includes(s.name) && bar.textContent.includes(s.result) && bar.textContent.includes(s.needed)); assert.deepEqual([bar.className, bar.children[2].children[1].style.left], [s.met ? 'meter' : 'meter miss', (s.limit * 100).toFixed(2) + '%']); });
/* A test window and a year are buttons: the numbers follow, and nothing is shown that isn't known */
const tests = judged.job.steps.find((s) => s.event === 'plan').windows, results = judged.job.steps.filter((s) => s.event === 'tested'); assert.equal($('wins').children.length, tests.length);
tests.forEach((w, i) => {
  $('wins').children[i].onclick(); check(judged, w.test); assert.equal(figures()['After real costs'], money(results[i].profit)); assert.equal(figures()['Just holding'], '–');
  assert.equal(said('scope'), span(w.test)); assert.ok(seen('differ') && said('read').startsWith('Window ' + (i + 1) + ': tuned on ')); $('wins').children[i].onclick(); assert.ok(!seen('differ'));
});
const year = tests[0].test[0].slice(0, 4); $('periods').children.find((b) => b.textContent === year).onclick(); check(judged, [year + '-01-01', year + '-12-31']); $('periods').children[0].onclick(); check(judged);
/* A trade: what it paid is what the report says, and the buttons go through all of them */
const trades = judged.result.trades; for (let i = trades.length - 1; i >= 0; i -= 1) {
  const t = trades[i]; await rest(); assert.deepEqual([said('which-trade'), said('earned'), row('facts', 'Fees'), row('facts', 'Funding'), row('facts', 'Market impact')], [count(i + 1) + ' of ' + count(trades.length), money(t.profit) + ' USDT', money(-t.costs.fees), money(t.costs.funding), money(-t.costs.impact)]); assert.equal($('last').disabled, i === 0); if (i) $('last').onclick();
}
/* The candles are the ones that the app sent. If their page is gone, the trade is told without them. */
assert.equal(said('candle').startsWith('One candle: 1 hour.'), true); const places = $('candles').children[0].children.map((p) => p.kept.d.split('M').length - 1); assert.equal(places.reduce((a, b) => a + b, 0), 2 * hours.length);
await open(judged.job, judged.result, Object.fromEntries(trades.map((_, i) => ['/api/runs/' + (next + 1) + '/candles?trade=' + i, { error: 'the saved page with the candles is gone' }])));
assert.deepEqual([seen('trade'), said('candle'), said('earned')], [true, 'The candles of this trade can’t be shown: the saved page with the candles is gone.', money(trades.at(-1).profit) + ' USDT']);

/* Dragging chooses the same days as the picture shows, and Escape is not needed: the button brings all back. The keys read a day. */
const first = tests[0].test[0], last = tests.at(-1).test[1], long = number(last) - number(first) + 1, at = (d) => (number(d) - number(first) + .5) / long * 1000, e = (clientX, clientY = 10) => ({ clientX, clientY, pointerId: 1 }), third = date(number(first) + 3), tenth = date(number(first) + 10);
$('over').onpointerdown(e(at(tenth))); $('over').onpointermove(e(at(third))); $('over').onpointerup(e(at(third))); assert.equal(said('scope'), span([third, tenth])); check(judged, [third, tenth]); $('periods').children[0].onclick();
$('over').onkeydown({ key: 'ArrowRight', preventDefault() {} }); assert.ok(said('read').startsWith(day(first) + ': account ')); assert.ok(seen('cross')); $('over').onblur(); assert.ok(!seen('cross'));
/* The limit stays in this browser, and moves the orange line only */
const before = asked.length, was = said('sums'); $('loss').value = '25'; $('loss').oninput(); assert.deepEqual([[...saved], said('share'), said('sums'), asked.length], [[['valain-loss', '25']], '25%', was, before]); assert.deepEqual([$('loss').kept.min, $('loss').kept.max], ['2', '40']);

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
  $('over').onpointerdown(e(x, y)); $('over').onpointerup(e(x, y)); clicked += 1; assert.deepEqual([said('earned'), row('facts', 'In')], [money(crowd[i].profit) + ' USDT', day(crowd[i].opened.slice(0, 10)) + ', ' + crowd[i].opened.slice(11, 16)]);
}
assert.ok(clicked > 300, clicked + ' trades were clicked');

/* While it runs: how far it is, and no result is shown before it is there. The trades come at the end. */
const until = (event, n = 1) => { let left = n; return judged.job.steps.findIndex((s) => s.event === event && !(left -= 1)) + 1; }, part = (n, more = {}) => ({ ...judged.job, state: 'running', time: new Date().toISOString(), steps: judged.job.steps.slice(0, n), ...more });
await open(part(until('try', 3))); assert.deepEqual([said('word'), said('tried').startsWith('3 of 8 combinations tried'), $('cells').children.filter((c) => c.className === 'on').length], ['Window 1 of 2, learning', true, 3]); assert.ok(parts().includes('stopping') && !seen('trade') && !seen('ends') && said('closed').includes('when the run has ended') && figures()['After real costs'] === '–');
const n = await open(part(until('tested'))); assert.equal(figures()['After real costs'], money(results[0].profit)); assert.ok($('account').all().some((p) => p.className === 'beat'));
$('hide').checked = true; $('hide').onchange(); assert.ok(!page.textContent.includes(money(results[0].profit).slice(1)), 'a hidden result is shown'); $('hide').checked = false; $('hide').onchange();
/* It can be stopped, after a question */
$('stop').onclick(); assert.ok(seen('sure')); $('no').onclick(); assert.ok(!seen('sure')); state.answers['/api/jobs/' + n + '/stop'] = { stopping: true }; $('stop').onclick(); await $('yes').onclick(); assert.deepEqual([asked.at(-1), said('stop'), $('stop').disabled], [['/api/jobs/' + n + '/stop', { method: 'POST' }], 'Stopping…', true]);
/* Then the rest of its steps comes, and the page changes by itself */
state.answers['/api/jobs/' + n + '?after=' + until('tested')] = { ...judged.job, number: n, time: undefined, steps: [] }; await tick(1);
const more = { ...judged.job, number: n, steps: judged.job.steps.slice(until('tested')) }; more.time = undefined;
const live = part(until('tested'), {}); const m = await open(live, judged.result); state.answers['/api/jobs/' + m + '?after=' + until('tested')] = { ...live, number: m, state: 'done', steps: judged.job.steps.slice(until('tested')) }; await tick(1); assert.deepEqual([said('word'), figures()['After real costs']], ['PRACTICE', money(end.costs[1].profit)]);

/* Played again it looks as while it ran, and then the result is back */
$('watch').onclick(); assert.ok(seen('playing') && !seen('stopping') && !seen('trade')); $('slider').oninput({ target: { value: String(until('try', 3)) } }); assert.equal(said('word'), 'Window 1 of 2, learning'); assert.ok(said('more').startsWith('A replay')); $('result').onclick(); assert.equal(said('word'), 'PRACTICE'); check(judged);

/* Failed, stopped by the human, or its program died: it says so, and what is known stays */
for (const [st, tail, word, why] of [['failed', [{ event: 'end', state: 'failed', why: 'no Docker' }], 'It failed', 'Why: no Docker. All its tries'], ['stopped', [{ event: 'end', state: 'stopped' }], 'It was stopped', 'You stopped it. All its tries'], ['stopped', [], 'It was stopped', 'The program that did it has ended. All its tries']]) {
  const job = part(until('tested'), { state: st }); job.steps = [...job.steps, ...tail]; await open(job); assert.ok(said('word') === word && said('reason').startsWith(why), said('reason')); assert.ok(!seen('stopping') && seen('picture') && !seen('trade')); assert.equal(figures()['After real costs'], money(results[0].profit)); assert.equal(figures().Won, '–'); assert.ok(said('closed').includes('this run saved none'));
}
await open({ ...backtest.job, state: 'failed', steps: [{ event: 'say', text: 'checking' }, { event: 'end', state: 'failed', why: 'too few trades' }] }); assert.deepEqual([said('word'), seen('figures'), seen('picture')], ['It failed', false, false]);

/* Without its saved result the steps still give the account, and the page says what is missing */
await open(judged.job, { error: 'the saved result of run 3 is gone' }); assert.deepEqual([said('word'), figures()['After real costs'], figures().Won, seen('trade'), $('scores').children.length], ['PRACTICE', money(end.costs[1].profit), '–', false, 0]); assert.ok(said('closed').includes('the saved result of run 3 is gone') && said('words').includes('The three scores aren’t shown: the saved result of run 3 is gone.'));
/* The report is gone, but the trades are there: then only the scores are missing, and each trade has one figure for all costs */
await open(judged.job, { ...judged.result, scores: null, trades: trades.map(({ costs, ...t }) => t) }); assert.ok(said('words').includes('the report of this verdict is gone') && seen('trade')); assert.deepEqual([row('facts', 'Fees'), row('facts', 'All costs')], [undefined, money(trades.at(-1).profit - move(trades.at(-1)))]);
/* A run from before the numbers of P9.6 has no largest fall in the report, but the days give it; what holding made isn't known */
const old = structuredClone(backtest.job); delete old.steps.at(-1).honest; await open(old, backtest.result); assert.deepEqual([figures()['Just holding'], figures()['Largest fall']], ['–', (backtest.job.steps.at(-1).honest.worst_fall_share * 100).toFixed(2) + '%']);
/* Steps are missing: no picture that would be wrong, but the numbers of the report */
await open({ ...judged.job, steps: judged.job.steps.filter((s) => !(s.event === 'tested' && s.window === 1)) }, judged.result); assert.deepEqual([seen('picture'), figures()['After real costs'], figures()['Largest fall']], [false, money(end.costs[1].profit), (end.honest.worst_fall_share * 100).toFixed(2) + '%']); assert.ok(said('more').startsWith('Some steps could not be written down'));

/* An exam: its number and its window, and nobody asks for its result */
const begun = asked.length, exam = await open({ exam: 3, state: 'done', stopping: false, window: 2, of: 21, steps: [{ event: 'end', saved: 'x', costs: judged.job.steps.at(-1).costs }] }); assert.deepEqual([said('title'), said('word'), parts()], ['Exam 3', 'Window 2 of 21, finished', ['answer']]);
assert.ok(!asked.slice(begun).some(([url]) => url.startsWith('/api/runs/')), 'the result of an exam is asked for'); assert.equal($('which').children[0].children[0].textContent, exam + '. Exam 3, finished');
/* A number that isn't there, and no run at all */
state.answers = answers({ '/api/jobs/999?after=0': { error: 'there is no job 999' } }); location.hash = '999'; await rest(); await tick(); assert.deepEqual([said('problem'), parts()], ['there is no job 999', []]);
state.answers = answers({ '/api/jobs': { jobs: [] } }); location.hash = ''; await rest(); await tick(6); assert.ok(seen('none') && !seen('answer'));
/* All it ever asked for: its own addresses, and only to stop a run it sent something */
assert.ok(asked.every(([url, sent]) => /^\/api\/(backup|jobs|jobs\/\d+\?after=\d+|runs\/\d+|runs\/\d+\/candles\?trade=\d+)$/.test(url) ? sent === undefined : /^\/api\/jobs\/\d+\/stop$/.test(url)));
console.log('OK');
