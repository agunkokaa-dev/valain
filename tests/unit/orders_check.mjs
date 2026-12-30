/* P10.29: the days of a run in another order. Each account is taken apart again into its days, and its fall is worked out a second time from them. */
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';

const { BLOCK, DRAWN, MANY, MOST, counted, deep, hit, mixed, pillars, view, way } = await import(pathToFileURL(process.argv[2]));
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, a + ' is not ' + b);

/* 35 days, each with a result of its own, so that a day can be known by it. So few that the picture has every day. */
const days = Array.from({ length: 35 }, (_, i) => (i % 3 ? 1 : -2) * (20 + i)), wallet = 10000, a = mixed(days, wallet, 1), used = days.map(() => 0);
assert.deepEqual([a.falls.length, a.lines.length, a.lines.every((l) => l.length === days.length)], [MANY, DRAWN, true]);
assert.deepEqual(a.own, days.map((_, i) => days.slice(0, i + 1).reduce((s, v) => s + v, 0)));
a.lines.forEach((line, k) => {
  const order = line.map((v, i) => days.indexOf(v - (line[i - 1] ?? 0))); assert.ok(!order.includes(-1)); order.forEach((d) => { used[d] += 1; });
  order.forEach((d, i) => { if (i % BLOCK) assert.equal(d, (order[i - 1] + 1) % days.length); }); // a piece stays together, and after the last day comes the first
  let worst = 0; for (let i = -1; i < line.length; i += 1) for (let j = i; j < line.length; j += 1) { const top = wallet + (line[i] ?? 0); worst = Math.max(worst, (top - wallet - (line[j] ?? 0)) / top); } near(a.falls[k], worst);
});
assert.ok(Math.min(...used) > 60 && Math.max(...used) < 125, String(used)); // 90 on average: no day is left out, the first and the last neither
/* The same number gives the same accounts, and another number others */
assert.deepEqual(mixed(days, wallet, 1), a); const other = mixed(days, wallet, 2); assert.ok(a.falls.filter((v, i) => v === other.falls[i]).length < 25);

/* Days that only win never fall. What is lost completely can't come back, and no fall is larger than all of it. */
assert.ok(mixed(days.map(() => 5), 1000, 1).falls.every((v) => v === 0));
const gone = mixed(Array.from({ length: 200 }, (_, i) => i % 2 ? 100 : -120), 1000, 1); assert.ok(gone.falls.every((v) => v === 1) && gone.lines.every((l) => l.at(-1) === -1000));
/* A long run has fewer places in the picture, and its last day is one of them */
{ const long = Array.from({ length: 1095 }, (_, i) => i % 7 - 3), b = mixed(long, 1000, 1); assert.ok(b.own.length <= 150 && b.lines.every((l) => l.length === b.own.length)); assert.equal(b.own.at(-1), long.reduce((s, v) => s + v, 0)); }

/* The middle and 1 in 20: of 1% to 100% in any order, 5 are at 96% or more */
const hundred = Array.from({ length: 100 }, (_, i) => ((i * 37) % 100 + 1) / 100); assert.deepEqual(deep(hundred), { middle: .51, bad: .96 }); assert.equal(hundred.filter((v) => v >= deep(hundred).bad).length, 5);
/* Exactly at the limit counts, also if adding up made it a little less */
assert.deepEqual([hit(.2, .2), hit(.2 - 1e-12, .2), hit(.1999, .2)], [true, true, false]);
/* The bars and the sentence say the same at every limit, also for what lies right at the edge of a bar */
for (const falls of [a.falls, gone.falls, hundred, hundred.map((v) => v - 1e-12), [0, .4, .9]]) { const found = counted(falls); assert.equal(found.length, MOST + 1); for (let limit = 2; limit <= MOST; limit += 1) assert.equal(found.slice(limit).reduce((s, n) => s + n, 0), falls.filter((v) => hit(v, limit / 100)).length); }

/* The shapes, by hand */
assert.equal(way([5, -5], (v) => (10 - v) / 20), 'M0 500.0L500.0 250.0L1000.0 750.0');
assert.deepEqual([pillars([0, 5, 10, 0], 10, 0, 2), pillars([0, 5, 10, 0], 10, 2, 4)], ['M275.0 1000V500.0h200.0V1000Z', 'M525.0 1000V0.0h200.0V1000Z']);
{ const v = view(a), y = (line) => line.split('L').slice(1).map((s) => Number(s.split(' ')[1])); assert.deepEqual([v.lines.length, v.falls, v.middle, v.bad], [DRAWN, a.falls, deep(a.falls).middle, deep(a.falls).bad]); assert.ok([v.own, ...v.lines].every((l) => y(l).every((at) => at >= 0 && at <= 1000))); assert.ok(1000 * v.y(a.own.at(-1)) - y(v.own).at(-1) < .1 && counted(a.falls).every((n) => n < v.high)); } // nothing sticks out
console.log('OK');
