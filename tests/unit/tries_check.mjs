/* P10.7: what the Research page says about the runs of an idea. Run by test_research.py, which
   gives the answer of /api/research, the job of its verdict, and the saved verdict. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const { about, added, changed, compared, dots, ends, entries, fall, fell, gone, heaped, laid, left, live, marked, moved, nearest, neighbours, nothing, nth, read, result, rows, settings, title, without } = await import(pathToFileURL(process.argv[2]));
const { read: retold } = await import(pathToFileURL(process.argv[2].replace('tries.mjs', 'runs.mjs')));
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
const saved = job.steps.filter((s) => s.event === 'try').map(plain), { maps, out } = settings(job.steps), [fixed, ...searches] = maps; assert.equal(out, 0);
same([maps.map((m) => m.window), maps.map((m) => m.of)], [[null, 1, 2], [null, 2, 2]]); // the fixed ones first
same([...searches.flatMap((m) => m.tries), ...fixed.tries], saved);
same(fixed.tries.map((t) => t.params), verdict.configurations.map((c) => c.params)); fixed.tries.forEach((t, i) => near(t.profit, verdict.configurations[i].profit));
same([found.whole, found.tuned], [fixed.tries.map((t) => t.sharpe), searches.flatMap((m) => m.tries.map((t) => t.sharpe))]);
for (const { tries } of maps) { // the rules have n from 2 to 40 and k from -1.5 to 3
  const { x, y, dots: drawn } = laid(tries, run.source, 'n', 'k'); same([x.low, x.high, y.low, y.high], [2, 40, -1.5, 3]);
  same(drawn.map((d) => JSON.stringify(plain(d))).sort(), tries.map((t) => JSON.stringify(t)).sort());
  for (const d of drawn) { near(2 + d.x * 38, d.params.p_n); near(-1.5 + (1 - d.y) * 4.5, d.params.p_k); same([d.look, d.same, d.beside], [d.sharpe > 0 ? 'plus' : 'minus', 1, 0]); }
  const most = Math.max(...tries.map((t) => Math.abs(t.sharpe))) || 1; for (const d of drawn) near(d.much * most, Math.abs(d.sharpe));
}
/* One value: the Sharpe ratio goes up. Three: two are chosen, and tries at one place stay apart in the list. Fewer than 30 settings are fine. */
const of3 = (a, b, c, sharpe) => ({ params: { p_a: a, p_b: b, p_c: c }, sharpe, trades: 1, profit: sharpe }), text3 = 'let a = ??(0..10, default 5)\n# let b = ??(7..8, default 7)\nlet b = ??(0.1..0.5, default 0.1)\nlet c = ??(1..3, default 1)';
const three = [of3(10, 0.5, 1, -2), of3(0, 0.1, 3, 1), of3(0, 0.1, 1, 0.5), of3(5, 0.3, 2, 0)], place = ({ dots: d }) => d.map((e) => [e.x, Number((1 - e.y).toFixed(9)), e.sharpe]), signs = ({ marks }) => marks.map((m) => [Number(m.value.toFixed(9)), Number(m.at.toFixed(9))]);
same(place(laid(three, text3, 'a', 'b')), [[0, 0, 1], [0, 0, 0.5], [0.5, 0.5, 0], [1, 1, -2]]);
same(place(laid(three, text3, 'c', 'a')), [[0, 0, 0.5], [0, 1, -2], [0.5, 0.5, 0], [1, 0, 1]]);
const single = laid(three, text3, 'a', null); same([single.y.low, single.y.high, signs(single.y)], [-2, 1, [[-2, 1], [-1, 0.666666667], [0, 0.333333333], [1, 0]]]); // at the top is 0
same(single.dots.map((d) => [d.look, d.much]), [['plus', 0.25], ['plus', 0.5], ['minus', 0], ['minus', 1]]); // exactly 0 is not above 0
/* The numbers at an axis: only those within the range, and also the last one if 0.1 + 2 * 0.1 is a little more than 0.3 */
same(signs(single.x), [[0, 0], [5, 0.5], [10, 1]]);
const axis = (low, high) => { const { x } = laid([of3(low, 1, 1, 1), of3(high, 1, 1, 1)], `let a = ??(${low}..${high}, default ${low})`, 'a', null); return [signs(x), ends('a', x)]; };
same(axis(4, 24), [[[10, 0.3], [20, 0.8]], 'a, from 4 to 24']);
same(axis(0.1, 0.3), [[[0.1, 0], [0.2, 0.5], [0.3, 1]], 'a, from 0.1 to 0.3']);
same(axis(1234567, 1234569)[1], 'a, from 1234567 to 1234569');
same(laid([of3(0, 1, 1, 1)], 'let a = ??(- 5..5, default 1)', 'a', null).x.low, -5); // the parser takes the space too
/* Three tries at one place are set side by side, in the same order as on the slider; two far apart aren't. Many stay within 30 pixels. */
const crowd = laid([of3(5, 0.3, 1, -1), of3(5, 0.3, 2, 1), of3(0, 0.1, 1, 1), of3(5, 0.3, 3, 2)], text3, 'a', 'b').dots;
same(crowd.map((d) => [d.params.p_c, d.same, d.beside]), [[1, 1, 0], [1, 3, -10], [2, 3, 0], [3, 3, 10]]);
same([nth(crowd, 0), nth(crowd, 2)], ['1 of 4, from left to right', '3 of 4, from left to right. 3 tries have this place, so they are set side by side.']);
const packed = laid(Array.from({ length: 60 }, (_, i) => of3(5, 0.3, i, 1)), text3, 'a', 'b').dots.map((d) => d.beside); near(packed[0], -15); near(packed.at(-1), 15); assert.equal(new Set(packed).size, 60);
assert.equal(read(three[0]), 'a = 10, b = 0.5, c = 1: Sharpe ratio −2.00, 1 trade, −2.00 USDT');
same(place(single).map(([x, y]) => [x, y]), [[0, Number((2.5 / 3).toFixed(9))], [0, 1], [0.5, Number((2 / 3).toFixed(9))], [1, 0]]);
same(place(laid([of3(5, 1, 1, 1)], 'let a = ??(5..5, default 5)', 'a', null)), [[0.5, 1, 1]]); // one possible value: in the middle
/* Of an exam the file has only its windows, and a try whose search is missing isn't put to another one */
same(settings([{ event: 'begin' }, { event: 'window', window: 1, of: 21 }, { event: 'end', state: 'done' }]), { maps: [], out: 0 });
const step = (event, more) => ({ event, ...more }), tried = (v) => step('try', three[v]);
same(settings([tried(0), step('train', { window: 1, of: 2 }), tried(1), step('test', { window: 1 }), step('tested', { window: 1 }), tried(2), step('configurations'), tried(3)]).maps.map((m) => [m.window, m.tries]), [[null, [three[3]]], [1, [three[1]]]]);
/* Whatever step is missing, a try is never put into another window, and those left out are counted */
const whole = [step('train', { window: 1, of: 2 }), tried(0), step('test', { window: 1 }), step('tested', { window: 1 }), step('train', { window: 2, of: 2 }), tried(1), tried(2), step('test', { window: 2 }), step('tested', { window: 2 }), step('configurations'), tried(3)];
const left_ = (...gone_) => { const { maps: m, out: o } = settings(whole.filter((_, i) => !gone_.includes(i))); return [m.map((v) => [v.window, v.tries.length]), o]; };
same(left_(), [[[null, 1], [1, 1], [2, 2]], 0]); same(left_(4), [[[null, 1], [1, 1]], 2]); same(left_(2, 4), [[[null, 1], [1, 1]], 2]); same(left_(9), [[[1, 1], [2, 2]], 1]);
for (const bad of [{ trades: null }, { sharpe: undefined }, { profit: 'x' }, { params: { p_a: 1 } }, { params: undefined }]) same(settings([step('train', { window: 1, of: 1 }), tried(0), step('try', { ...three[1], ...bad })]), { maps: [{ window: 1, of: 1, tries: [three[0]] }], out: 1 });
same(settings([step('train', { window: 1, of: 1 })]), { maps: [], out: 0 }); // begun, but nothing tried yet

/* The words of the map, and of runs that can't be shown */
same([title({ number: 6 }, maps), title(null, [])], ['Settings map of run 6', 'Settings map']); // no other run's name over an error
same([without({ number: 6 }, 0), without({ number: 6 }, 1), without({ number: 6 }, 40)], ['', '1 try of run 6 isn’t on this map: in its file a step or a number is missing.', '40 tries of run 6 aren’t on this map: in its file a step or a number is missing.']);
assert.match(about({ luck: {} }, true), /fair picture\. .* and the luck line belongs to them\.$/); assert.ok(!/luck/.test(about({ luck: null }, true)) && /tuned on/.test(about({ luck: {} }, false)));
same([[], [3], [5, 3], [5, 4, 3, 2, 1], [8, 7, 6, 5, 4, 3], [9, 8, 7, 6, 5, 4, 3]].map((n) => gone(n).split(/ (?:isn|aren)’t/)[0]), ['', 'Run 3', 'Runs 5 and 3', 'Runs 5, 4, 3, 2 and 1', 'Runs 8, 7, 6, 5, 4 and 1 other', 'Runs 9, 8, 7, 6, 5 and 2 others']);
assert.equal(gone([3]), 'Run 3 isn’t shown: its file is gone or can’t be read. It may belong here.');
const idea = (tries, made_up, exams) => nothing({ tries, made_up, exams });
same([idea(0, 0, 0), nothing(undefined)], ['No run yet. Your agent starts them.', 'No run yet. Your agent starts them.']);
assert.equal(idea(1, 0, 0), 'There is no practice run to show, but the record keeps 1 try. The files of those runs are gone or can’t be read.');
assert.equal(idea(0, 12, 0), 'There is no practice run to show, but the record keeps 12 tries on made-up data. The files of those runs are gone or can’t be read.');
assert.equal(idea(21, 2, 1), 'There is no practice run to show, but the record keeps 21 tries (those of exams too) and 2 tries on made-up data. Exams aren’t shown here, and the files of any other runs are gone or can’t be read.');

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

/* P10.20. What can be chosen: the ideas, newest first, then the strategies without one, and the random rules as one. Every run is in exactly one. */
const ran = (number, strategy, more) => ({ number, strategy, idea: null, made_up: false, ...more });
const many = [ran(10, 'null'), ran(9, 'random_90'), ran(8, 'b'), ran(7, 'a', { idea: 1 }), ran(6, 'random_01'), ran(5, 'a'), ran(4, 'b'), ran(3, 'random_02', { made_up: true }), ran(2, 'random_rules'), ran(1, 'lost', { idea: 7 })];
const chosen_ = entries({ ideas: [{ number: 1 }, { number: 2 }], runs: many }); same(chosen_.map((e) => [e.key, e.runs.map((r) => r.number)]), [['2', []], ['1', [7]], ['null', [10]], ['b', [8, 4]], ['a', [5]], ['random_02', [3]], ['random_rules', [2]], ['lost', [1]], ['random-rules', [9, 6]]]);
same(chosen_.flatMap((e) => e.runs.map((r) => r.number)).sort(), many.map((r) => r.number).sort()); same(new Set(chosen_.map((e) => e.key)).size, chosen_.length); same(entries({ ideas: [], runs: [] }), []);
/* What changed, marked in the rules */
const text_ = (l) => l.map(([kind, words]) => kind ? kind + '(' + words + ')' : words).join(' '), shown_ = (a, b) => marked('dsl 1\nstrategy x\n' + a, 'dsl 1\nstrategy y\n' + b).map(text_);
same(shown_('let n = 5\nlong when a > n\nstoploss 5%', 'let n = 7 # new\nlong when a > n\nleverage 2'), ['let n = del(5) ins(7)', 'long when a > n', 'ins(leverage 2)', 'del(stoploss 5%)']);
same([shown_('long when a and b', 'long when a and c and b'), shown_('long when a and a', 'long when a'), shown_('x 1', 'x 1')], [['long when a and ins(c and) b'], ['long when a del(and a)'], ['x 1']]);
same(shown_('long when (close > x\n and a > 1)  # so\nshort when (close < x\n and b > 1)', 'long when close > x\nshort when (close < x\n\n and b > 2)'), ['long when del((close > x and a > 1)) ins(close > x)', 'short when (close < x and b > del(1)) ins(2))']); // a rule over two lines is one rule, and is compared with its own
same(shown_('exit long when a\nlong when a', 'long when b\nexit long when c'), ['long when del(a) ins(b)', 'exit long when del(a) ins(c)']); // each with its own kind of rule
/* The six nearest, by hand. One value: 4 is 1, 3, 3, 4, 4, 5 and 6 away from the others, and the first of two at the same distance comes first. */
const at_ = (...v) => ({ params: Object.fromEntries(v.map((x, i) => ['p_' + 'abc'[i], x])), profit: v[0] - 5 }), wide = 'let a = ??(0..10, default 5)\nlet b = ??(0..1000, default 5)\nlet c = ??(1..3, default 1)';
same(nearest([0, 1, 3, 4, 7, 8, 9, 10].map((a) => at_(a)), 3, wide), [2, 1, 4, 0, 5, 6]);
/* Of two that are as near, the one with the lower values comes first, in whatever order the map has them */
{ const five_ = [at_(5, 500), at_(6, 500), at_(4, 500), at_(5, 400), at_(5, 600), at_(6.5, 500), at_(3.5, 500), at_(5, 650)], picks = (list) => nearest(list, list.findIndex((t) => t.params.p_a === 5 && t.params.p_b === 500), wide).map((i) => Object.values(list[i].params).join()); same(picks(five_), ['4,500', '5,400', '5,600', '6,500', '3.5,500', '5,650']); same(picks([...five_].reverse()), picks(five_)); }
/* Two values, from (5, 500): .1 = 100 of 1000, .15 = 1.5 of 10, .2, .3, .4, .5; and .71 is left out */
same(nearest([at_(5, 500), at_(5, 900), at_(8, 500), at_(5, 600), at_(3, 500), at_(0, 500), at_(10, 1000), at_(6.5, 500)], 0, wide), [3, 7, 4, 2, 1, 5]);
/* Three, from (5, 500, 2): 0, .17 = three times .1, .22 = .2 and .1, .4, .45, .5 = .3 and .4; and .87 is left out */
same(nearest([at_(8, 900, 2), at_(5, 500, 2.8), at_(7, 500, 2.2), at_(5, 500, 2), at_(5, 500, 2), at_(0, 0, 1), at_(6, 600, 2.2), at_(9.5, 500, 2)], 3, wide), [4, 6, 2, 1, 7, 0]);
same(nearest([at_(0), at_(9), at_(5)], 0, wide), [2, 1]); same(nearest([at_(3)], 0, wide), []); // fewer than seven: all the others
const near_ = [at_(4), at_(5), at_(6), at_(7)]; // the profit of each is its value less 5: exactly 0 didn't earn
same([neighbours(near_, [0, 1, 2]), neighbours(near_, [0, 1]), neighbours(near_, [2]), neighbours(near_, [1]), neighbours(near_, [])], ['Of its 3 nearest settings, 1 earned money.', 'Of its 2 nearest settings, none earned money.', 'The only other setting earned money.', 'The only other setting didn’t earn money.', 'There is no other setting to compare it with.']);
/* All tries in a row, on the scale that also has 0 and the luck line */
const row_ = heaped([{ sharpe: 1 }, { sharpe: 1 }, { sharpe: 0.5 }, { sharpe: -1 }], 2); same(row_.marks.map((m) => [m.value, Number(m.at.toFixed(9))]), [[-1, 0], [0, 0.333333333], [1, 0.666666667], [2, 1]]);
same([row_.spots.map((s) => [Number(s.x.toFixed(9)), s.under]), row_.high, row_.luck], [[[0.666666667, 0], [0.666666667, 1], [0.5, 0], [0, 0]], 2, 1]); same([heaped([{ sharpe: 2 }], null).luck, heaped([{ sharpe: 2 }], 2).spots[0].under], [null, 0]);
/* Window by window: every try of its search, and the value that its step says was chosen */
const tests = job.steps.filter((s) => s.event === 'test'), after = job.steps.filter((s) => s.event === 'tested'); assert.equal(tests.length, 2);
for (const name of ['n', 'k']) {
  const { list, low, high, x } = rows(retold(job, job.steps), maps, name, run.source); same([low, high, x(low), x(high)], name === 'n' ? [2, 40, 0, 1] : [-1.5, 3, 0, 1]);
  same(list.map((w) => [w.window, w.chosen, w.profit]), tests.map((s, i) => [s.window, s.params['p_' + name], after[i].profit])); same(list.map((w) => w.tries), searches.map((m) => m.tries));
}
const windows_ = (...chosen) => ({ list: chosen.map((c) => ({ chosen: c })), low: 2, high: 40 }); same([moved(windows_(9, null, 30, 4), 'n'), moved(windows_(9, 9), 'n'), moved(windows_(null), 'n')], ['The chosen n lay between 4 and 30, in a range from 2 to 40.', 'Every window chose n = 9, in a range from 2 to 40.', 'No value is chosen yet.']);
const begun = rows({ windows: [{ test: ['x', 'y'], params: null, profit: null }, { test: ['y', 'z'], params: null, profit: null }] }, [{ window: 1, tries: [at_(4)] }], 'a', wide); same(begun.list.map((w) => [w.window, w.tries.length, w.chosen, w.profit]), [[1, 1, null, null]]); // a search that goes on, and a window that hasn't begun
/* The bar: exactly at the ceiling is allowed, one more isn't. Without one, or with one of 0, nothing breaks. */
const bar = (...a) => { const { used, more, past } = added(...a); return [used, more, past]; }; same([bar(50, 100, 25), bar(50, 100, 50), bar(50, 100, 51), bar(150, 100, 1), bar(0, 0, 1), bar(0, 0, 0)], [[0.5, 0.25, false], [0.5, 0.5, false], [0.5, 0.5, true], [1, 0, true], [1, 0, true], [1, 0, false]]);
same(bar(90, null, 10)[2], false);
same([added(1000, null, 1).text, added(1000, 1001, 1).text, added(1000, 1001, 2).text], ['Then 1,001 would be used. You set no ceiling.', 'Then 1,001 of your 1,001 would be used.', 'Then 1,002 of your 1,001 would be used. That is past your ceiling, so it would be refused.']);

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
const { honest } = job.steps.at(-1), { survival } = honest; let hits = 0;
assert.deepEqual(survival.limits.map((r) => r.limit), Array.from({ length: 39 }, (_, i) => i + 2)); // every place of the slider
for (const { limit, hit, quickest } of survival.limits) {
  const [all, some_, at, watched, first] = live({ number: 3, honest }, 1000, limit).starts.replace('none', '0').match(/\d+/g).map(Number); hits += hit;
  assert.deepEqual([all, some_, at, watched, first ?? null], [survival.starts, hit, limit, 5, quickest]);
}
assert.ok(hits > 0 && survival.limits.at(-1).hit === 0);
console.log('OK');
