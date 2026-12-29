/* P10.25: what moves ends exactly where it belongs, and nothing moves for somebody who asked for less motion. */
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const folder = dirname(process.argv[2]), place = mkdtempSync(join(tmpdir(), 'motion')); writeFileSync(join(place, 'package.json'), '{"type":"module"}');
for (const name of ['motion.mjs', 'runs.mjs']) writeFileSync(join(place, name), readFileSync(join(folder, name), 'utf8').replaceAll("'/static/", "'./"));
const { dropped, grown, partway, rolled, seen, still } = await import(pathToFileURL(join(place, 'motion.mjs')));

/* A figure keeps its form on the way: sign, digits, commas and percent. The last one is the text itself. */
const steps = (a, b) => [0, 0.5, 1].map((p) => partway(a, b, p));
assert.deepEqual(steps('+1,000.00', '−3,000.50'), ['+1,000.00', '−1,000.25', '−3,000.50']);
assert.deepEqual(steps('119', '1,119'), ['119', '619', '1,119']); assert.deepEqual(steps('4.86%', '12.00%'), ['4.86%', '8.43%', '12.00%']); assert.deepEqual(steps('53%', '40%'), ['53%', '47%', '40%']);
for (const [a, b] of [['–', '+5.00'], ['+5.00', '–'], ['5%', '5'], ['not known', '7']]) assert.deepEqual(steps(a, b), [b, b, b]); // no number, or another unit: at once

/* A stand-in for what moves */
let calm = false; const frames = [], ran = [], eyes = [], clock = performance.now();
Object.assign(globalThis, { matchMedia: () => ({ matches: calm }), requestAnimationFrame: (f) => frames.push(f), IntersectionObserver: class { constructor(tell) { this.tell = tell; } observe(box) { eyes.push([box, this]); } disconnect() { this.off = true; } } });
const look = () => { const [, eye] = eyes.shift(); eye.tell([{ isIntersecting: false }]); assert.ok(!eye.off); eye.tell([{ isIntersecting: true }]); assert.ok(eye.off); }, animated = (e) => ({ ...e, animate(how, when) { ran.push([this, how, when]); } });

/* Figures run, and stop if another list takes their place */
const list = (...texts) => { const found = texts.map((data) => ({ firstChild: { data, isConnected: true } })); return { found, querySelectorAll: () => found }; }, box = list('+10.00', '5', '–'), text = () => box.found.map((d) => d.firstChild.data);
const redraw = (...texts) => rolled(box, () => box.found.splice(0, 9, ...list(...texts).found));
redraw('+20.00', '5', '+1.00'); assert.deepEqual([text(), frames.length], [['+10.00', '5', '+1.00'], 2]); frames.shift()(performance.now() + 200); assert.match(text()[0], /^\+1\d\.\d\d$/); while (frames.length) frames.shift()(clock + 9999); assert.deepEqual(text(), ['+20.00', '5', '+1.00']);
redraw('+30.00', '5', '+1.00'); const gone = box.found[0].firstChild; gone.isConnected = false; frames.shift()(performance.now()); assert.equal(frames.length, 0);
calm = true; redraw('+90.00', '6', '7'); assert.deepEqual([text(), frames.length], [['+90.00', '6', '7'], 0]); calm = false;

/* Bars: the first ones wait until they are seen, then only those that changed grow, from the length they had */
const bar = (name, className, left, width) => { const row = { querySelector: () => ({ textContent: name }) }; return animated({ className, style: { left, width }, parentNode: { parentNode: row } }); }, rows = { all: [], querySelectorAll() { return this.all; } };
grown(rows, () => { rows.all = [bar('a', 'won', '50%', '20%'), bar('b', 'lost', '10%', '40%')]; }); assert.equal(ran.length, 0); look(); assert.deepEqual(ran.map(([, how]) => how), [[{ left: '50%', width: 0 }, { left: '50%', width: '20%' }], [{ left: 'calc(10% + 40%)', width: 0 }, { left: '10%', width: '40%' }]]); ran.length = 0;
grown(rows, () => { rows.all = [bar('b', 'lost', '10%', '40%'), bar('a', 'won', '50%', '30%')]; }); assert.deepEqual(ran.map(([, how]) => how), [[{ left: '50%', width: '20%' }, { left: '50%', width: '30%' }]]); ran.length = 0;

/* Dots: all of them once, the random ones before Claude's, and each ends where it is drawn */
const dots = { grey: Array.from({ length: 88 }, () => animated({})), claude: Array.from({ length: 30 }, () => animated({})) }; dropped({ querySelectorAll: (q) => dots[q.replace('path.', '')] ?? [] }); look();
assert.equal(ran.length, 118); assert.ok(ran.every(([, how]) => how.at(-1).transform === 'none' && how.at(-1).opacity === 1)); const last = ran.slice(0, 88).at(-1)[2].delay, first = ran[88][2].delay; assert.ok(first >= last); assert.ok(Math.max(...ran.map(([, , w]) => w.delay + w.duration)) < 3000);

/* Drawn again before it was seen: it still moves once */
const part = {}; let moved = 0; seen(part, () => { moved += 1; }); seen(part, () => { moved += 1; }); for (const [, eye] of eyes.splice(0)) if (!eye.off) eye.tell([{ isIntersecting: true }]); assert.equal(moved, 1);

calm = true; assert.ok(still()); seen({}, assert.fail); assert.equal(eyes.length, 0);
console.log('OK');
