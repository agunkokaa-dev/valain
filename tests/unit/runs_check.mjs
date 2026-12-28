/* P10.6: what the Backtest page says about a run. Run by test_runs.py, which gives the job as the
   app sends it, and the saved verdict and its report. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { pathToFileURL } from 'node:url';

const { account, date, lanes } = await import(pathToFileURL(join(dirname(process.argv[2]), 'account.mjs')));
const { candle, length, money, read, ticks, tuned, values } = await import(pathToFileURL(process.argv[2]));
const [job, verdict, report] = process.argv.slice(3).map((f) => readFileSync(f, 'utf8')).map((t, i) => i < 2 ? JSON.parse(t) : t);
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-6, a + ' is not ' + b);

/* Small things: a number is rounded as Python does it in the report, not as toLocaleString does. */
assert.deepEqual([1234567.891, -0.004, 0, 1.005, -1000, 999.999].map(money), ['+1,234,567.89', '0.00', '0.00', '+1.00', '−1,000.00', '+1,000.00']);
assert.deepEqual(['1h', '15m', '1d', '1m'].map(candle), ['1 hour', '15 minutes', '1 day', '1 minute']);
assert.equal(length(['2020-02-01', '2020-03-01']), 30);
assert.equal(values({ p_n: 84, p_k: 0.30000000000000004 }), 'n = 84, k = 0.3');
assert.deepEqual(tuned('let n = ??(20..100, default 55) # let m = ??(1..2, default 1)\nlet k=??( -1.5 .. 3.0 ,default 2.0)\nlet z = 3'), ['n from 20 to 100', 'k from -1.5 to 3.0']);
assert.deepEqual(tuned('let k = ??(- 5..- 1, default -2)'), ['k from -5 to -1']); // the parser takes the space too
assert.deepEqual(tuned('let n = ?? (20..100, default 55)\nlet k = ??\n  (1..2, default 1)'), ['n from 20 to 100', 'k from 1 to 2']);
assert.equal(ticks(NaN, NaN).length, 2); // and doesn't go on for ever
for (const [low, high] of [[0, 0], [0, 5073.15], [-1930.9, 1602.5], [-0.02, 0], [0, 1e6], [-3, 200]]) {
  const t = ticks(low, high);
  assert.ok(t[0] <= low && t.at(-1) >= high && t.length > 1 && t.length < 7 && t.some((v) => v === 0), String([low, high, t]));
}

/* At the end the page says the same as the saved verdict and its report. */
const run = read(job, job.steps), real = verdict.costs.find((c) => c.name === 'After real costs');
assert.equal(run.windows.length, verdict.windows.length);
run.windows.forEach((w, i) => {
  const saved = verdict.windows[i];
  assert.deepEqual([w.profit, w.trades, w.params, w.pairs], [saved.profit, saved.trades, saved.params, saved.pairs]);
  assert.ok(w.state === 'done' && w.tried === w.tries && w.all[w.chosen] === JSON.stringify(w.params));
  assert.ok(report.includes(money(w.profit).replace('+', '').replace('−', '-')), money(w.profit));
});
near(run.total, real.profit); assert.equal(run.trades, real.trades);
assert.deepEqual(run.end.costs, verdict.costs);
for (const c of run.end.costs) assert.ok(report.includes(`| ${c.name} | ${c.trades.toLocaleString('en-US')} | ${money(c.profit).replace('+', '').replace('−', '-')} |`), c.name);
assert.deepEqual([run.end.answer, run.end.reason], [verdict.answer, verdict.reason]); assert.ok(report.includes(run.end.reason));
assert.deepEqual(run.windows.flatMap((w) => w.days), verdict.days.map((d) => d.normal));
assert.equal(run.random.tried, verdict.configurations.length);
/* The account ends at the saved result, falls as far as the saved largest fall in percent, and its picture goes from the first tested day to the last. */
const line = account(run, job.wallet), places = verdict.days.map((_, i) => lanes(line, null, .1).x(line.first + i));
near(line.sums.at(-1), real.profit); assert.equal(line.sums.length, verdict.days.length); assert.deepEqual([line.first, line.last].map(date), verdict.tested);
assert.ok(verdict.honest.worst_fall_share > 0 && Math.abs(Math.max(0, ...line.falls) - verdict.honest.worst_fall_share) < 1e-12);
assert.ok(places[0] === 0 && Math.abs(places.at(-1) + 1 / places.length - 1) < 1e-9 && places.every((x, i) => !i || x > places[i - 1]));

/* While it runs: every start of the file gives a page, and nothing is shown before it happened. */
for (let n = 0; n < job.steps.length; n += 1) {
  const part = read({ ...job, state: 'running' }, job.steps.slice(0, n)), tested = job.steps.slice(0, n).filter((s) => s.event === 'tested').length;
  assert.ok(part.done.length === tested && !part.end && part.windows.filter((w) => ['learning', 'trading'].includes(w.state)).length <= 1);
  if (tested) near(account(part, job.wallet).sums.at(-1), part.total);
  assert.ok(part.log.filter((l) => l.result).length === tested);
}
/* A run whose program died says so, a failed one says why, and one that was stopped says by whom. */
const half = job.steps.slice(0, 9), said = (state, ...more) => read({ ...job, state }, [...half, ...more]).log.at(-1).text;
assert.match(said('stopped'), /the program that did it has ended/);
assert.equal(said('stopped', { event: 'end', state: 'stopped' }), 'stopped by you');
assert.equal(said('failed', { event: 'end', state: 'failed', why: 'no Docker' }), 'failed: no Docker');

/* A verdict that ends after its first windows: the others are neither done nor counted. */
const more = job.steps.map((s) => s.event === 'plan' ? { ...s, windows: [...s.windows, s.windows[0]] } : s), early = read(job, more);
assert.ok(early.done.length === early.windows.length - 1 && early.windows.at(-1).state === 'waiting'); near(early.total, real.profit);
/* What was under way when a run ended is not under way any more. */
for (const event of ['train', 'try', 'test']) for (const end of [[], [{ event: 'end', state: 'stopped' }]]) {
  const n = job.steps.findIndex((s) => s.event === event) + 1, states = (state) => read({ ...job, state }, [...job.steps.slice(0, n), ...end]).windows.map((w) => w.state);
  assert.equal(states('stopped')[0], 'ended'); if (!end.length) assert.equal(states('running')[0], event === 'test' ? 'trading' : 'learning');
}
/* The runner leaves out a step that it can't write. Whatever is missing, the page still says the rest. */
assert.ok(!run.log.some((l) => /could not be written/.test(l.text)) && !run.missing);
for (const event of ['plan', 'train', 'try', 'test', 'tested', 'configurations']) {
  const part = read(job, job.steps.filter((s) => s.event !== event));
  assert.ok(part.windows.every((w) => w.tried <= w.tries) && !(part.random?.tried > part.random?.tries), event);
  if (event !== 'try') assert.ok(part.missing && part.log.some((l) => /could not be written/.test(l.text)), event);
}
/* One result that is missing makes the total wrong, so none is shown: at the end, and while the next window runs. */
for (const w of early.done.keys()) {
  const holes = job.steps.filter((s) => !(s.event === 'tested' && s.window === w + 1)), next = holes.findIndex((s) => s.event === 'train' && s.window === w + 2);
  assert.ok(read(job, holes).missing && (next < 0 || read({ ...job, state: 'running' }, holes.slice(0, next + 1)).missing), 'window ' + (w + 1));
}
assert.ok(!early.missing);
/* A backtest without trades, and a search: it has no account and names no best. */
const days = ['2021-01-01', '2021-01-02'], none = read({ ...job, kind: 'backtest', days }, [{ event: 'say', text: 'backtest at normal' }, { event: 'tested', window: 1, trades: 0, profit: 0, days: [0, 0] }]);
assert.deepEqual([none.total, none.trades, none.done.length, account(none, 100).sums, account(none, 100).falls], [0, 0, 1, [0, 0], [0, 0]]);
const search = read({ ...job, kind: 'hyperopt', days }, [{ event: 'train', window: 1, of: 1, train: days, tries: 1, text: 'searching' }, { event: 'try', params: { p_n: 3 }, trades: 1, profit: 5, sharpe: 1 }, { event: 'end', state: 'done' }]);
assert.deepEqual([search.windows[0].state, search.windows[0].tried, search.windows[0].params, search.done.length, account(search, 100)], ['done', 1, null, 0, null]);
console.log('OK');
