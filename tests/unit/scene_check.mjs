/* P10.23: the settings in 3D. Run by test_research.py, which gives the job of a verdict with two tuned values.
   scene.mjs has the places and shapes, turn.mjs the canvas and the ways to turn it; here a stand-in for a canvas writes down what is painted. */
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [folder, ...files] = process.argv.slice(2), load = (name) => import(pathToFileURL(join(folder, name)));
const { ABOVE, APART, SIDE, START, between, camera, cut, hit, landscape, ridges, skin, sorted, tilted, turned } = await load('scene.mjs'), { laid, rows, settings } = await load('tries.mjs'), { read } = await load('runs.mjs');
const [told, job] = files.map((f) => JSON.parse(readFileSync(f, 'utf8'))), same = assert.deepEqual, near = (a, b, room = 1e-9) => assert.ok(Math.abs(a - b) <= room, a + ' is not ' + b), close = (a, b) => a.forEach((v, i) => near(v, b[i]));

/* A shape is cut where it passes 0: by hand, a triangle with one corner at 1 and two at -1 */
const tent = [[0, 1, 0], [1, -1, 0], [0, -1, 1]];
same([cut(tent, 1), cut(tent, -1)], [[[0, 0, 0.5], [0, 1, 0], [0.5, 0, 0]], [[0, 0, 0.5], [0.5, 0, 0], [1, -1, 0], [0, -1, 1]]]);
const over = [[0, 0, 0], [1, 2, 0], [2, 0, 0]]; same([cut(over, 1), cut(over, -1), cut([[0, 0, 0], [1, 0, 0], [0, 0, 1]], 1)], [over, [], []]); // what only touches 0 has nothing below, and a flat piece has no height

/* The skin, by hand: the circle through the first three has its middle at (.1, .1) and leaves the fourth out, so the square is cut from the second to the third. The fifth is too far away. */
const five = [[0, 0], [0.2, 0], [0, 0.2], [0.25, 0.25], [1, 1]]; same(skin(five), [[0, 1, 2], [1, 2, 3]]);
same(skin(five, 0.28), []); same(skin(five, 0.283), [[0, 1, 2], [1, 2, 3]]); // the longest edge there is .2828
same([skin([]), skin(five.slice(0, 2)), skin([[0, 0], [0.1, 0], [0.2, 0]]), skin([[0.1, 0.1], [0.1, 0.1], [0.2, 0.2]])], [[], [], [], []]); // three in a row have no surface
/* On a grid, where four always lie on one circle, the ground is covered once, without a hole. At random no edge is longer than the limit. */
const grid = Array.from({ length: 121 }, (_, i) => [(i % 11) / 10, Math.floor(i / 11) / 10]), size = (at, [a, b, c]) => Math.abs((at[b][0] - at[a][0]) * (at[c][1] - at[a][1]) - (at[c][0] - at[a][0]) * (at[b][1] - at[a][1])) / 2;
const all = skin(grid); same(all.length, 200); near(all.reduce((s, t) => s + size(grid, t), 0), 1);
let seed = 5; const chance = () => (seed = seed * 16807 % 2147483647) / 2147483647, random = Array.from({ length: 60 }, () => [chance(), chance()]), joined = skin(random); assert.ok(joined.length > 60);
for (const t of joined) for (const [a, b] of [[0, 1], [1, 2], [0, 2]]) assert.ok(Math.hypot(random[t[a]][0] - random[t[b]][0], random[t[a]][1] - random[t[b]][1]) <= APART);

/* Two values: each try at the place of its values and as high as its saved step. The rules have n from 2 to 40 and k from -1.5 to 3. */
const run = told.runs.find((r) => r.number === job.number), { maps } = settings(job.steps), parts = new Map(); let part = null;
for (const s of job.steps) if (s.event === 'train' || s.event === 'configurations') parts.set(s.window ?? null, part = []); else if (s.event === 'try') part.push(s);
for (const { window, tries } of maps) {
  const luck = window === null ? run.luck.sharpe : null, scene = landscape(laid(tries, run.source, 'n', 'k').dots, luck), steps = parts.get(window); same([scene.tries.length, scene.chosen, scene.luck], [steps.length, [], luck]);
  for (const s of steps) close(scene.tries.find((t) => t.id === JSON.stringify(s.params)).at, [(s.params.p_n - 2) / 38, s.sharpe, 1 - (s.params.p_k + 1.5) / 4.5]);
  assert.ok(scene.low <= Math.min(0, ...steps.map((s) => s.sharpe)) && scene.high >= Math.max(0, luck ?? 0, ...steps.map((s) => s.sharpe)));
}
/* Its skin has no other corners than tries, and new ones only at height 0 */
const hills = Array.from({ length: 40 }, () => ({ x: chance(), y: chance(), sharpe: chance() * 2 - 1, params: { p_a: chance() } })), hilly = landscape(hills, null); assert.ok(hilly.shapes.some((s) => s.side > 0) && hilly.shapes.some((s) => s.side < 0));
for (const { side, points } of hilly.shapes) for (const [x, y, z] of points) assert.ok(y * side >= 0 && (y === 0 || hills.some((h) => h.x === x && h.sharpe === y && h.y === z)));

/* One value: the same verdict as if only n had been tuned. A ridge for each window in the order of time, each corner a saved step, and the ring at the value that its step says was chosen. */
const only = { ...job, steps: job.steps.map((s) => s.params ? { ...s, params: { p_n: s.params.p_n } } : s) }, one = settings(only.steps).maps, found = rows(read(only, only.steps), one, 'n', run.source), scene = ridges(found, 'n'), tests = job.steps.filter((s) => s.event === 'test');
const searches = [...parts].filter(([w]) => w !== null); same(scene.tries.length, searches.reduce((n, [, s]) => n + s.length, 0)); same([scene.luck, scene.chosen.map((c) => [c.window, c.value])], [null, tests.map((s) => [s.window, s.params.p_n])]);
searches.forEach(([w, steps], i) => { for (const s of steps) assert.ok(scene.tries.some((t) => t.window === w && t.at[0] === (s.params.p_n - 2) / 38 && t.at[1] === s.sharpe && t.at[2] === i / (searches.length - 1))); });
job.steps.filter((s) => s.event === 'tested').forEach((s, i) => same(scene.chosen[i].earned, s.profit > 0));
/* By hand: one ridge that passes 0 between .25 and .75 is one shape on each side. A window without a try has none, and one that isn't tested yet has no colour. */
const made = (tries, chosen, profit) => ({ window: 1, tries: tries.map(([v, sharpe]) => ({ params: { p_a: v }, sharpe })), chosen, profit }), x = (v) => v / 4, small = ridges({ x, list: [made([[3, -1], [1, 1], [0, 2]], 1, null), { ...made([], 2, 5), window: 2 }] }, 'a');
same(small.shapes.map((s) => [s.side, s.points]), [[1, [[0, 0, 0], [0, 2, 0], [0.25, 1, 0], [0.5, 0, 0], [0.75, 0, 0]]], [-1, [[0, 0, 0], [0.5, 0, 0], [0.75, -1, 0], [0.75, 0, 0]]]]); same(small.chosen.map((c) => [c.window, c.at, c.earned]), [[1, [0.25, 1, 0], null]]); same([small.low, small.high], [-1, 2]);
same([made([[3, -1], [1, 1]], 2, 1), made([[3, -1]], 3, 0)].map((w) => ridges({ x, list: [w] }, 'a').chosen.map((c) => [c.value, c.earned])), [[], [[3, false]]]); // a chosen value whose step is missing gets no ring, and exactly 0 isn't earned

/* Turning: from the side one sees right and up, from above right and back, and a quarter turn brings the back to the left */
close(turned(SIDE, [1, 2, 0.75]), [0.5, -2, 0.25]); close(turned(ABOVE, [1, 2, 0.75]), [0.5, 0.25, 2]); close(turned({ yaw: Math.PI / 2, pitch: 0 }, [0.5, 1, 0]), [-0.5, -1, 0]);
same([tilted(START, 0, 9).pitch, tilted(START, 0, -9).pitch], [Math.PI / 2, 0]); close([tilted({ yaw: 3, pitch: 1 }, 1, 0).yaw], [4 - 2 * Math.PI]); // never from below, and round and round
same([between(START, ABOVE, 0), between(START, ABOVE, 1)], [START, ABOVE]); near(Math.abs(between({ yaw: 3, pitch: 0 }, { yaw: -3, pitch: 0 }, 0.5).yaw), Math.PI); // the short way round
/* The same height has the same length everywhere, the sheet is as high as a try with that ratio, and all of it stays in the picture */
const lucky = landscape(hills, 1.5);
for (let yaw = -3; yaw <= 3; yaw += 0.5) for (const pitch of [0, 0.4, 1, Math.PI / 2]) {
  const see = camera({ yaw, pitch }, lucky, 800, 400), tall = (px, z, y) => see([px, 0, z])[1] - see([px, y, z])[1]; near(tall(0, 0, 1), tall(0.9, 0.3, 1), 1e-9); near(tall(0.5, 0.5, 1.5), tall(0, 1, 3) / 2, 1e-9);
  for (const px of [0, 1]) for (const z of [0, 1]) for (const y of [lucky.low, 0, lucky.luck]) { const [a, b] = see([px, y, z]); assert.ok(a > 50 && a < 750 && b > 50 && b < 350); }
  /* A click finds the try that is there, however it is turned */
  for (const t of lucky.tries) { const [a, b] = see(t.at); if (!lucky.tries.some((q) => q !== t && Math.hypot(see(q.at)[0] - a, see(q.at)[1] - b) < 1)) assert.equal(hit(see, lucky.tries, a + 0.3, b - 0.3), t); }
}
assert.equal(hit(() => [0, 0, 0], [], 1, 1), null); { const two = [{ at: [0.5, 1, 0] }, { at: [0.5, 1, 1] }], see = camera(SIDE, lucky, 800, 400); assert.equal(hit(see, two, ...see(two[0].at)), two[1]); assert.equal(hit(see, two.reverse(), ...see(two[0].at)), two[0]); } // of two at one spot the one in front
same(sorted(SIDE, [0.5, 1, 0], (z) => [0, 0, z]), [0, 0.5, 1]); same(sorted({ yaw: Math.PI, pitch: 0 }, [0.5, 1, 0], (z) => [0, 0, z]), [1, 0.5, 0]); // the back is painted first

/* ---------- the canvas ---------- */
const place = mkdtempSync(join(tmpdir(), 'turn')); writeFileSync(join(place, 'package.json'), '{"type":"module"}'); for (const name of ['turn.mjs', 'scene.mjs', 'runs.mjs']) writeFileSync(join(place, name), readFileSync(join(folder, name), 'utf8').replaceAll("'/static/", "'./"));
const frames = [], heard = {}; let still = false, paints = 0, wide = 800; Object.assign(globalThis, { requestAnimationFrame: (f) => { frames.push(f); }, matchMedia: (q) => ({ matches: still && q.includes('reduce') }), addEventListener: (name, does) => { heard[name] = does; }, devicePixelRatio: 2 });
const { space } = await import(pathToFileURL(join(place, 'turn.mjs'))), texts = [], g = new Proxy({}, { get: (o, k) => k in o ? o[k] : (...a) => { if (k === 'clearRect') { paints += 1; texts.length = 0; } if (k === 'fillText') texts.push(a[0]); return k === 'measureText' ? { width: 20 } : undefined; }, set: (o, k, v) => { o[k] = v; return true; } });
const holder = {}, canvas = { getContext: () => g, getBoundingClientRect: () => ({ x: 10, y: 20, width: wide, height: 400 }) }, buttons = ['left', 'right', 'side', 'above', 'start'].map((turn) => ({ dataset: { turn } })), picks = [], it = space(holder, canvas, buttons, (t) => picks.push(t));
const press = (turn) => buttons.find((b) => b.dataset.turn === turn).onclick(), what = { scene: lucky, x: { name: 'a', marks: [{ at: 0, text: '7' }] }, z: { name: 'b', marks: [{ at: 1, text: '8' }] }, y: [{ value: 1, text: '9' }], said: 'Luck 1.50', id: lucky.tries[3].id, window: null, near: [lucky.tries[4].id] };
holder.onpointermove({}); holder.onpointerup({}); heard.resize(); same([paints, picks], [0, []]); // nothing to show yet
it.show(what); same([paints, it.look(), canvas.width, canvas.height, [...texts].sort()], [1, START, 1600, 800, ['7', '8', '9', 'Luck 1.50', 'a', 'b']]);
it.show({ ...what, scene: { ...lucky, luck: null } }); assert.ok(!texts.includes('Luck 1.50')); it.show(what);
{ const many = Array.from({ length: 200 }, (_, i) => ({ at: i / 199, text: 'w' + i })); it.show({ ...what, z: { name: 'b', marks: many } }); const n = texts.filter((v) => /^w/.test(v)).length; assert.ok(texts.includes('w0') && n > 3 && n < 30, n + ' numbers'); it.show(what); } // those without room are left out
/* A click picks, a drag turns. The other button does nothing. */
const at = (t) => { const [a, b] = it.where(t); return { clientX: a + 10, clientY: b + 20, button: 0 }; }, click = (t) => { holder.onpointerdown(at(t)); holder.onpointerup(at(t)); };
click(lucky.tries[7]); same(picks, [lucky.tries[7]]); const before = it.look(); holder.onpointerdown({ clientX: 100, clientY: 100, button: 0 }); holder.onpointermove({ clientX: 103, clientY: 100 }); same(it.look(), before); holder.onpointermove({ clientX: 200, clientY: 50 }); holder.onpointerup({ clientX: 200, clientY: 50 });
same(picks.length, 1); assert.ok(it.look().yaw > before.yaw && it.look().pitch < before.pitch); click(lucky.tries[9]); same(picks[1], lucky.tries[9]); { const was = it.look(); holder.onpointerdown({ clientX: 1, clientY: 1, button: 2 }); holder.onpointermove({ clientX: 99, clientY: 9 }); holder.onpointerup({}); same([picks.length, it.look()], [2, was]); }
/* The keyboard: each arrow turns, and other keys go on to the browser */
const key = (k, more = {}) => { let stopped = false; const was = it.look(); holder.onkeydown({ key: k, ...more, preventDefault() { stopped = true; } }); const now = it.look(); return [stopped, Math.sign(now.yaw - was.yaw), Math.sign(now.pitch - was.pitch)]; };
same(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Tab'].map((k) => key(k)), [[true, -1, 0], [true, 1, 0], [true, 0, -1], [true, 0, 1], [false, 0, 0]]); same(key('ArrowLeft', { altKey: true }), [false, 0, 0]);
/* The buttons glide there, and less motion means at once. A key on the way stops it. */
press('above'); same([frames.length, it.look() === ABOVE], [1, false]); frames.shift()(performance.now() + 100); const half = it.look().pitch; assert.ok(half > 0.1 && half < Math.PI / 2 && frames.length === 1); frames.shift()(performance.now() + 9999); same([it.look(), frames.length], [ABOVE, 0]);
press('side'); key('ArrowDown'); const held = it.look(); frames.shift()(performance.now() + 9999); same([it.look(), frames.length], [held, 0]);
still = true; for (const [turn, view] of [['side', SIDE], ['above', ABOVE], ['start', START]]) { press(turn); same(it.look(), view); } press('left'); assert.ok(it.look().yaw < START.yaw); press('right'); near(it.look().yaw, START.yaw); same(frames.length, 0);
/* A picture that isn't laid out yet is left alone */
wide = 0; const count = paints; it.paint(); same(paints, count);
console.log('OK');
