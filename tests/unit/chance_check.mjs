/* P10.21: the numbers of the check against chance, and what the pages make of them. Run by test_random_rules.py, which compares the table of chance.mjs with the one in chance-check.md.
   The places of the dots are worked out by hand. What reaches the pages is in page_check.mjs and backtest_check.mjs. */
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const folder = process.argv[2], at = (name) => pathToFileURL(join(folder, name)).href; registerHooks({ resolve: (name, context, next) => next(name.startsWith('/static/') ? at(name.slice(8)) : name, context) });
const { CLAUDE, LEAST, NEEDED, RANDOM, TEXTS, alike, answer, missing, piled, twins, yardstick } = await import(at('chance.mjs'));

/* The answer of P7.12, counted from the table, and the four that can't earn: two have too few trades, two have no result */
assert.equal(answer(), 'Claude’s ideas did not beat chance: 9 of 30 earned, 34 of 90 random rules did, and 18 were needed.');
const numbers = (list) => list.map((t) => t.number); assert.deepEqual([numbers(RANDOM.filter((t) => t.few && t.usdt !== null)), numbers(RANDOM.filter((t) => t.usdt === null)), CLAUDE.filter((t) => t.few), LEAST, NEEDED], [[44, 74], [65, 88], [], 30, 18]);
assert.equal(missing(), 'Hollow: fewer than 30 trades, so it can’t count (random rules 44 and 74). Random rules 65 and 88 have no dot: with 10 trades or fewer they have no result, so they didn’t earn.');
assert.ok(!RANDOM.some((t) => t.few && t.earned) && RANDOM.some((t) => t.few && t.usdt > 0)); // one of the two earned money, and still doesn't count
assert.deepEqual([numbers(CLAUDE), numbers(RANDOM)], [30, 90].map((n) => Array.from({ length: n }, (_, i) => i + 1))); // each text once, and in its order
/* Idea 5 has the random texts 5, 35 and 65 as its twins */
for (const n of [1, 5, 30]) assert.deepEqual(twins(n).map((t) => [t.claude, t.number, t.name]), [[true, n, CLAUDE[n - 1].name], ...[0, 30, 60].map((more) => [false, n + more, 'random_' + String(n + more).padStart(2, '0')])]);

/* From -10 to 10, with dots an eighth as wide as the picture: -8 lies too near to -7 (a tenth is 2) and goes one level up, and so does -9 for Claude. The other side never matters, nor one without a result. */
const t = (claude, usdt, few = false) => ({ claude, usdt, few }), six = [t(true, -9), t(false, -8), t(true, -7), t(false, 10), t(false, -7), t(false, null, true), t(false, -5.5)], pile = piled(six, [], .125);
assert.deepEqual([pile.marks.map((m) => m.value), pile.marks.map((m) => m.at), pile.x(0)], [[-10, 0, 10], [0, .5, 1], .5]);
assert.deepEqual(pile.spots.map((s) => [s.t.usdt, Number(s.x.toFixed(9)), s.under]), [[-9, .05, 0], [-8, .1, 0], [-7, .15, 1], [10, 1, 0], [-7, .15, 1], [-5.5, .225, 0]]); assert.deepEqual(pile.high, { random: 2, claude: 2 });
/* A run far outside gets its place too, and each dot stays on its own side of 0. No two of one side are nearer than a dot in one level. */
const wide = piled(RANDOM, [-60000], .01); assert.ok(wide.x(-60000) >= 0 && wide.spots.length === 88 && wide.spots.every((s) => (s.x > wide.x(0)) === (s.t.usdt > 0)));
for (const room of [.0075, .02, .035]) { const { spots, high } = piled(TEXTS, [], room); assert.equal(spots.length, 118); for (const a of spots) { assert.ok(a.under < high[a.t.claude ? 'claude' : 'random']); assert.ok(!spots.some((b) => b !== a && b.t.claude === a.t.claude && b.under === a.under && Math.abs(a.x - b.x) < room)); } }

/* The yardstick is only for a backtest on the same coins, days, candles and money */
const job = { kind: 'backtest', made_up: false, pairs: ['SOLUSDT', 'BTCUSDT', 'SXPUSDT'], days: ['2021-01-01', '2023-12-31'], timeframe: '1h', wallet: 10000, stake_amount: 1000, max_open_trades: 3 }; assert.ok(alike(job));
for (const other of [{ kind: 'verdict' }, { kind: 'hyperopt' }, { made_up: true }, { pairs: ['BTCUSDT', 'SOLUSDT'] }, { pairs: ['BTCUSDT', 'SOLUSDT', 'ETHUSDT'] }, { pairs: [...job.pairs, 'ETHUSDT'] }, { days: ['2021-01-02', '2023-12-31'] }, { days: ['2021-01-01', '2023-12-30'] }, { days: undefined }, { timeframe: '4h' }, { wallet: 5000 }, { stake_amount: 500 }, { max_open_trades: 2 }]) assert.ok(!alike({ ...job, ...other }), JSON.stringify(other));
assert.deepEqual([yardstick(1, 30), yardstick(0, 30), yardstick(-1, 300), yardstick(5, 29)], ['On these coins and days 34 of 90 random rules earned money, too.', 'On these coins and days 34 of 90 random rules earned money.', 'On these coins and days 34 of 90 random rules earned money.', 'On these coins and days 34 of 90 random rules earned money, too. This run has fewer than 30 trades. There, that was too few to count.']);
assert.equal(yardstick(5, 40, true), 'This run is one of the 90 random rules. On these coins and days 34 of them earned money.'); // it isn't compared with itself
console.log('OK');
