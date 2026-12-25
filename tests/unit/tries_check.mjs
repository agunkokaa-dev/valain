/* P10.7: what the Research page says about the runs of an idea. Run by test_research.py, which
   gives the answer of /api/research, the job of its verdict, and the saved verdict. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const { changed, compared, dots, left, live, result } = await import(pathToFileURL(process.argv[2]));
const [told, job, verdict] = process.argv.slice(3).map((f) => JSON.parse(readFileSync(f, 'utf8')));

/* The page compares what the verdict compared: the configurations over all its tested days. */
const run = told.runs.find((r) => r.number === job.number), found = dots(job.steps);
assert.equal(found.whole.length, verdict.configurations.length);
assert.equal(found.tuned.length + found.whole.length, job.steps.filter((s) => s.event === 'try').length);
const daily = (days) => { const mean = days.reduce((a, b) => a + b, 0) / days.length; return mean / Math.sqrt(days.reduce((a, b) => a + (b - mean) ** 2, 0) / days.length) * Math.sqrt(365); };
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, a + ' is not ' + b);
[...found.whole].sort((a, b) => a - b).forEach((v, i) => near(v, verdict.configurations.map((c) => daily(c.days)).sort((a, b) => a - b)[i]));
const said = Object.fromEntries(compared(run, found).numbers), figure = (v) => v.toFixed(2).replace('-', '−');
assert.equal(said['Best try'], figure(Math.max(...found.whole)));
assert.equal(said['Luck alone, about'], figure(run.luck.sharpe));
assert.equal(said['Tries counted by then'], verdict.trials.counted.toLocaleString('en-US'));
assert.equal(said['Step by step, as judged'], figure(verdict.costs[1].sharpe));
assert.equal(result(run).profit, verdict.costs[1].profit);

/* Above the line is no proof, below it is no evidence, and without a verdict nothing is best. */
const made = (sharpe) => ({ luck: { trials: 1520, sharpe }, costs: [] });
assert.match(compared(made(1), { tuned: [9], whole: [0.5, 0.78] }).text, /reached 0\.78\. .* about 1\.00, so this is no evidence/);
assert.match(compared(made(0.5), { tuned: [], whole: [0.78] }).text, /no proof/);
for (const [r, d] of [[{ luck: null }, { tuned: [5], whole: [3] }], [made(1), { tuned: [5], whole: [] }]]) {
  const none = compared(r, d); assert.ok(!/finished/.test(compared({ ...r, answer: 'FAIL' }, d).text)); assert.match(none.text, /no luck line/); assert.ok(!none.numbers.length && !/\d/.test(none.text));
}

/* What changed, against the run before */
const of = (source, more = {}) => ({ source: 'dsl 1\nstrategy a\n' + source, kind: 'backtest', pairs: ['A'], days: ['x', 'y'], ...more });
const pair = (now, old) => changed([now, old], 0);
assert.equal(changed([of('long when a')], 0), 'First version');
assert.equal(pair(of('long when b  # new\nstoploss 5%'), of('long when a\nstoploss 5%')), 'Now: long when b');
assert.equal(pair(of('long when a'), of('long when a\nstoploss 5%')), 'Without: stoploss 5%');
assert.equal(pair(of('long when b'), of('long when a\nexit long when c\nstoploss 5%')), 'Now: long when b. Without: exit long when c; stoploss 5%');
assert.equal(pair(of('long when b', { pairs: ['B'], wallet: 5 }), of('long when a')), 'Now: long when b. Also other coins, other amounts');
assert.equal(pair(of('a', { stake_amount: 5000 }), of('a', { stake_amount: 1000 })), 'Same rules, other amounts');
assert.equal(pair(of('a', { made_up: false, snapshot: 's' }), of('a', { made_up: true, snapshot: 't' })), 'Same rules, on real data');
assert.equal(pair(of('a', { snapshot: 's' }), of('a', { snapshot: 't' })), 'Same rules, other data');
assert.equal(pair(of('long  when a # x'), of('long when a')), 'Same rules again');
assert.equal(pair(of('a', { days: ['x', 'z'] }), of('a')), 'Same rules, other days');
assert.equal(pair(of('a', { pairs: ['B'] }), of('a')), 'Same rules, other coins');
assert.equal(pair(of('a', { kind: 'verdict', days: null }), of('a')), 'Same rules, now a verdict');

assert.equal(left(1, null), 'No limit. It has used 1 try.');
assert.equal(left(1200, 1500), '1,200 tries used, 300 left.');
for (const used of [500, 700]) assert.match(left(used, 500), /none left\. Now your agent has to ask you\./);

/* About the human only */
const fell = (fall_share) => ({ honest: { fall_share } });
assert.deepEqual([live(fell(0.118), 1000, 10).over, live(fell(0.118), 1000, 12).over, live(fell(0), 1000, 2).over], [true, false, false]);
assert.equal(live(fell(0.118), 1000, 10).text, 'At its worst, 1,000 USDT would have lost 118 USDT. Your limit is 100 USDT.');
for (const none of [undefined, { honest: null }, fell(null)]) assert.equal(live(none, 1000, 10).title, 'Not known yet');
console.log('OK');
