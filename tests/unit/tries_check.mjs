/* P10.7: what the Research page says about the runs of an idea. Run by test_research.py, which
   gives the answer of /api/research, the job of its verdict, and the saved verdict. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const { changed, compared, dots, fall, fell, laid, left, live, result, settings } = await import(pathToFileURL(process.argv[2]));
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

/* The settings map: each dot is its saved step, none is lost and none is new, and dots() stays plain numbers */
const same = (a, b) => assert.deepEqual(a, b), plain = ({ params, sharpe, trades, profit }) => ({ params, sharpe, trades, profit });
const saved = job.steps.filter((s) => s.event === 'try').map(plain), maps = settings(job.steps), [fixed, ...searches] = maps;
same([maps.map((m) => m.window), maps.map((m) => m.of)], [[null, 1, 2], [null, 2, 2]]); // the fixed ones first
same([...searches.flatMap((m) => m.tries), ...fixed.tries], saved);
same(fixed.tries.map((t) => t.params), verdict.configurations.map((c) => c.params)); fixed.tries.forEach((t, i) => near(t.profit, verdict.configurations[i].profit));
same([found.whole, found.tuned], [fixed.tries.map((t) => t.sharpe), searches.flatMap((m) => m.tries.map((t) => t.sharpe))]);
for (const { tries } of maps) { // the rules have n from 2 to 40 and k from -1.5 to 3
  const { x, y, dots: drawn } = laid(tries, run.source, 'n', 'k'); same([x.low, x.high, y.low, y.high], [2, 40, -1.5, 3]);
  same(drawn.map((d) => JSON.stringify(plain(d))).sort(), tries.map((t) => JSON.stringify(t)).sort());
  for (const d of drawn) { near(2 + d.x * 38, d.params.p_n); near(-1.5 + d.y * 4.5, d.params.p_k); }
}
/* One value: the Sharpe ratio goes up. Three: two are chosen, and tries at one place stay apart in the list. Fewer than 30 settings are fine. */
const of3 = (a, b, c, sharpe) => ({ params: { p_a: a, p_b: b, p_c: c }, sharpe, trades: 1, profit: sharpe }), text3 = 'let a = ??(0..10, default 5)\n# let b = ??(7..8, default 7)\nlet b = ??(0.1..0.5, default 0.1)\nlet c = ??(1..3, default 1)';
const three = [of3(10, 0.5, 1, -2), of3(0, 0.1, 3, 1), of3(0, 0.1, 1, 0.5), of3(5, 0.3, 2, 0)], place = ({ dots: d }) => d.map((e) => [e.x, Number(e.y.toFixed(9)), e.sharpe]);
same(place(laid(three, text3, 'a', 'b')), [[0, 0, 1], [0, 0, 0.5], [0.5, 0.5, 0], [1, 1, -2]]);
same(place(laid(three, text3, 'c', 'a')), [[0, 0, 0.5], [0, 1, -2], [0.5, 0.5, 0], [1, 0, 1]]);
const single = laid(three, text3, 'a', null); same([single.y.low, single.y.high, single.y.marks], [-2, 1, [-2, -1, 0, 1]]);
same(place(single).map(([x, y]) => [x, y]), [[0, Number((2.5 / 3).toFixed(9))], [0, 1], [0.5, Number((2 / 3).toFixed(9))], [1, 0]]);
same(place(laid([of3(5, 1, 1, 1)], 'let a = ??(5..5, default 5)', 'a', null)), [[0.5, 1, 1]]); // one possible value: in the middle
/* Of an exam the file has only its windows, and a try whose search is missing isn't put to another one */
same(settings([{ event: 'begin' }, { event: 'window', window: 1, of: 21 }, { event: 'end', state: 'done' }]), []);
const step = (event, more) => ({ event, ...more }), tried = (v) => step('try', three[v]);
same(settings([tried(0), step('train', { window: 1, of: 2 }), tried(1), step('test', { window: 1 }), step('tested', { window: 1 }), tried(2), step('configurations'), tried(3)]).map((m) => [m.window, m.tries]), [[null, [three[3]]], [1, [three[1]]]]);
same(settings([step('train', { window: 1, of: 1 })]), []); // begun, but nothing tried yet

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
const down = (worst_fall_share, survival) => ({ number: 7, honest: { fall_share: 0.01, worst_fall_share, survival } });
assert.deepEqual([live(down(0.118), 1000, 10).over, live(down(0.118), 1000, 12).over, live(down(0), 1000, 2).over], [true, false, false]);
assert.equal(live(down(0.118), 1000, 10).text, 'At its worst, 1,000 USDT would have lost 118 USDT. Your limit is 100 USDT.');
for (const none of [undefined, { honest: null }, { honest: { fall_share: null } }]) assert.equal(live(none, 1000, 10).title, 'Not known yet');
/* Exactly at the limit is a hit, also at 29%, which goes wrong with share * 100 */
for (let limit = 2; limit <= 40; limit++) assert.deepEqual([live(down(limit * 10 / 1000), 1, limit).over, live(down(limit * 10 / 1000), 1, limit + 1).over], [true, false], limit);
/* 1,000, 750, 2,000, 1,700: the largest fall in USDT is 15%, but it was down 25% before */
const early = { number: 7, honest: { fall_share: 0.15, worst_fall_share: 0.25, survival: null } };
assert.equal(live(early, 1000, 20).title, 'No. Over all tested days it hit your limit');
assert.equal(live(early, 1000, 26).title, 'Yes. Over all tested days it stayed within your limit');
/* A run from before P9.6 has only the first number: never a "Yes" */
const old = { number: 7, honest: { fall_share: 0.15, fall: 300, holding: 1 } };
for (const limit of [2, 20, 40]) assert.deepEqual([live(old, 1000, limit).title, live(old, 1000, limit).share, live(old, 1000, limit).starts], ['Not known', null, '']);
assert.deepEqual([fell(old), fell(early), fell({ honest: null })], [null, 0.25, null]);
assert.deepEqual([fall(old), fall(early), fall({ honest: null }), fall({ honest: { fall_share: null } })], ['not known', '25.00%', '–', '–']);
for (const damaged of ['x', NaN, null]) assert.equal(live(down(damaged), 1000, 40).title, 'Not known');
/* Just within the limit doesn't look as if it were at it, and a hundredth of a millionth isn't within it */
assert.deepEqual([live(down(0.1996), 100, 20).text, fall(down(0.1996))], ['At its worst, 100 USDT would have lost 19 USDT. Your limit is 20 USDT.', '19.96%']);
assert.deepEqual([live(down(0.1996), 100, 20).over, live(down(0.2 - 1e-12), 100, 20).over], [false, true]);
/* A verdict that broke off after its first window has fewer days, and the answer says how many */
assert.equal(live(down(0.01, { starts: 0, watched: 180, tested: 90 }), 1000, 20).title, 'Yes. Over all 90 tested days it stayed within your limit');
assert.equal(live(down(0.3, { starts: 0, watched: 180, tested: 1 }), 1000, 20).title, 'No. Over the one tested day it hit your limit');

/* The sentence is the row of the saved table */
const limits = [{ limit: 2, hit: 32, quickest: 1 }, { limit: 20, hit: 2, quickest: 41 }, { limit: 21, hit: 1, quickest: 1 }, { limit: 40, hit: 0, quickest: null }];
const table = (more) => down(0.25, { starts: 32, watched: 180, tested: 1104, limits, ...more }), said_ = (limit, more) => live(table(more), 1000, limit).starts;
assert.equal(said_(2), 'Of 32 starting months, 32 would have hit your limit of 2% within 180 days. The quickest took 1 day.');
assert.equal(said_(20), 'Of 32 starting months, 2 would have hit your limit of 20% within 180 days. The quickest took 41 days.');
assert.equal(said_(21), 'Of 32 starting months, 1 would have hit your limit of 21% within 180 days. It took 1 day.');
assert.equal(said_(40), 'Of 32 starting months, none would have hit your limit of 40% within 180 days.');
assert.equal(said_(20, { starts: 0, tested: 115, limits: [] }), 'How many starting months would have hit your limit is not known: each is watched for 180 days, and only 115 days were tested.');
assert.match(said_(20, { starts: 0, tested: 1, limits: [] }), /and only 1 day was tested\.$/);
const { survival } = run.honest; let hits = 0;
assert.deepEqual(survival.limits.map((r) => r.limit), Array.from({ length: 39 }, (_, i) => i + 2)); // every place of the slider
for (const { limit, hit, quickest } of survival.limits) {
  const [all, some_, at, watched, first] = live(run, 1000, limit).starts.replace('none', '0').match(/\d+/g).map(Number); hits += hit;
  assert.deepEqual([all, some_, at, watched, first ?? null], [survival.starts, hit, limit, 5, quickest]);
}
assert.ok(hits > 0 && survival.limits.at(-1).hit === 0);
console.log('OK');
