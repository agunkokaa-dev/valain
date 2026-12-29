/* P10.23: the settings in 3D. Run by test_research.py, which gives the job of a verdict with two tuned values.
   scene.mjs has the places and shapes, turn.mjs the canvas and the ways to turn it; here a stand-in for a canvas writes down what is painted. */
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { brush } from './browser.mjs';

const [folder, ...files] = process.argv.slice(2), load = (name) => import(pathToFileURL(join(folder, name)));
const { ABOVE, APART, SIDE, START, between, camera, cut, front, hit, landscape, ridges, skin, sorted, tilted, turned } = await load('scene.mjs'), { laid, rows, settings } = await load('tries.mjs'), { read } = await load('runs.mjs');
const [told, job] = files.map((f) => JSON.parse(readFileSync(f, 'utf8'))), same = assert.deepEqual, near = (a, b, room = 1e-9) => assert.ok(Math.abs(a - b) <= room, a + ' is not ' + b), close = (a, b) => a.forEach((v, i) => near(v, b[i]));

/* A shape is cut where it passes 0: by hand, a triangle with one corner at 1 and two at -1 */
const tent = [[0, 1, 0], [1, -1, 0], [0, -1, 1]];
same([cut(tent, 1), cut(tent, -1)], [[[0, 0, 0.5], [0, 1, 0], [0.5, 0, 0]], [[0, 0, 0.5], [0.5, 0, 0], [1, -1, 0], [0, -1, 1]]]);
const over = [[0, 0, 0], [1, 2, 0], [2, 0, 0]]; same([cut(over, 1), cut(over, -1), cut([[0, 0, 0], [1, 0, 0], [0, 0, 1]], 1)], [over, [], []]); // what only touches 0 has nothing below, and a flat piece has no height

/* The skin, by hand: the circle through the first three has its middle at (.1, .1) and leaves the fourth out, so the square is cut from the second to the third. The fifth is too far away. */
let seed_ = 3; const chance_ = () => (seed_ = seed_ * 16807 % 2147483647) / 2147483647, five = [[0, 0], [0.2, 0], [0, 0.2], [0.25, 0.25], [1, 1]]; same(skin(five), [[0, 1, 2], [1, 2, 3]]);
same(skin(five, 0.28), []); same(skin(five, 0.283), [[0, 1, 2], [1, 2, 3]]); // the longest edge there is .2828
same([skin([]), skin(five.slice(0, 2)), skin([[0, 0], [0.1, 0], [0.2, 0]]), skin([[0.1, 0.1], [0.1, 0.1], [0.2, 0.2]]), skin([[0.3, 0.1], [0.3, 0.1], [0.3, 0.1]])], [[], [], [], [], []]); // three in a row have no surface
/* On a grid, where four always lie on one circle, the ground is covered once, without a hole. At random no edge is longer than the limit. */
const grid = Array.from({ length: 121 }, (_, i) => [(i % 11) / 10, Math.floor(i / 11) / 10]), size = (at, [a, b, c]) => Math.abs((at[b][0] - at[a][0]) * (at[c][1] - at[a][1]) - (at[c][0] - at[a][0]) * (at[b][1] - at[a][1])) / 2;
{ const many = Array.from({ length: 1000 }, () => [0.4 + chance_() * 0.05, 0.6 + chance_() * 0.05]), from = performance.now(); assert.ok(skin(many).length > 1900); assert.ok(performance.now() - from < 5000); } // a search may have 1,000 tries, crowded in one place: it took 38 seconds once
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
const place = mkdtempSync(join(tmpdir(), 'turn')); writeFileSync(join(place, 'package.json'), '{"type":"module"}'); for (const name of ['turn.mjs', 'scene.mjs', 'runs.mjs', 'motion.mjs']) writeFileSync(join(place, name), readFileSync(join(folder, name), 'utf8').replaceAll("'/static/", "'./"));
const frames = [], heard = {}; let turns = 0; let still = false, wide = 800; Object.assign(globalThis, { requestAnimationFrame: (f) => { frames.push(f); }, matchMedia: (q) => ({ matches: still && q.includes('reduce') }), addEventListener: (name, does) => { heard[name] = does; }, devicePixelRatio: 2 });
const { space } = await import(pathToFileURL(join(place, 'turn.mjs'))), g = brush(20), texts = () => g.did.filter(([what]) => what === 'text').map((d) => d[2]);
const holder = {}, canvas = { getContext: () => g, getBoundingClientRect: () => ({ x: 10, y: 20, width: wide, height: 400 }) }, buttons = ['left', 'right', 'side', 'above', 'start'].map((turn) => ({ dataset: { turn } })), picks = [], it = space(holder, canvas, buttons, (t) => picks.push(t), () => { turns += 1; });
const press = (turn) => buttons.find((b) => b.dataset.turn === turn).onclick(), what = { scene: lucky, x: { name: 'a', marks: [{ at: 0, text: '7' }] }, z: { name: 'b', marks: [{ at: 1, text: '8' }] }, y: [{ value: 1, text: '9' }], said: 'Luck 1.50', id: lucky.tries[3].id, window: null, near: [lucky.tries[4].id] };
holder.onpointermove({ pointerId: 1 }); holder.onpointerup({ pointerId: 1 }); heard.resize(); same([g.painted, picks], [0, []]); // nothing to show yet
it.show(what); same([g.painted, it.look(), canvas.width, canvas.height, texts().sort()], [1, START, 1600, 800, ['7', '8', '9', 'Luck 1.50', 'a', 'b']]);
it.show({ ...what, scene: { ...lucky, luck: null } }); assert.ok(!texts().includes('Luck 1.50')); it.show(what);
{ const many = Array.from({ length: 200 }, (_, i) => ({ at: i / 199, text: 'w' + i })); it.show({ ...what, z: { name: 'b', marks: many } }); const n = texts().filter((v) => /^w/.test(v)).length; assert.ok(texts().includes('w0') && n > 3 && n < 30, n + ' numbers'); it.show(what); } // those without room are left out
/* A click picks, a drag turns. The other button does nothing. */
const at = (t) => { const [a, b] = it.where(t); return { clientX: a + 10, clientY: b + 20, button: 0, pointerId: 1 }; }, click = (t) => { holder.onpointerdown(at(t)); holder.onpointerup(at(t)); };
click(lucky.tries[7]); same(picks, [lucky.tries[7]]); const before = it.look(); const finger = (x, y, pointerId = 1) => ({ clientX: x, clientY: y, button: 0, pointerId }); holder.onpointerdown(finger(100, 100)); holder.onpointermove(finger(103, 100)); same([it.look(), turns], [before, 0]); holder.onpointermove(finger(200, 50)); assert.ok(turns > 0); const dragged = it.look(); holder.onpointerdown(finger(500, 300, 2)); holder.onpointermove(finger(510, 310, 2)); holder.onpointerup(finger(510, 310, 2)); holder.onpointercancel(finger(0, 0, 2)); same(it.look(), dragged); holder.onpointermove(finger(200, 50)); same(it.look(), dragged); holder.onpointermove(finger(260, 50)); assert.ok(it.look().yaw > dragged.yaw); holder.onpointermove(finger(200, 50)); holder.onpointerup(finger(200, 50)); // a second finger changes nothing, and the first one goes on
holder.onpointerdown(finger(100, 100)); holder.onpointercancel(finger(100, 100)); holder.onpointermove(finger(300, 100)); same(it.look(), dragged); // the browser took the finger away
same(picks.length, 1); assert.ok(it.look().yaw > before.yaw && it.look().pitch < before.pitch); click(lucky.tries[9]); same(picks[1], lucky.tries[9]); { const was = it.look(); holder.onpointerdown({ ...finger(1, 1), button: 2 }); holder.onpointermove(finger(99, 9)); holder.onpointerup(finger(99, 9)); same([picks.length, it.look()], [2, was]); }
/* The keyboard: each arrow turns, and other keys go on to the browser */
const key = (k, more = {}) => { let stopped = false; const was = it.look(); holder.onkeydown({ key: k, ...more, preventDefault() { stopped = true; } }); const now = it.look(); return [stopped, Math.sign(now.yaw - was.yaw), Math.sign(now.pitch - was.pitch)]; };
same(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Tab'].map((k) => key(k)), [[true, -1, 0], [true, 1, 0], [true, 0, -1], [true, 0, 1], [false, 0, 0]]); same(key('ArrowLeft', { altKey: true }), [false, 0, 0]);
/* The buttons glide there, and less motion means at once. A key on the way stops it. */
press('above'); same([frames.length, it.look() === ABOVE], [1, false]); frames.shift()(performance.now() + 100); const half = it.look().pitch; assert.ok(half > 0.1 && half < Math.PI / 2 && frames.length === 1); frames.shift()(performance.now() + 9999); same([it.look(), frames.length], [ABOVE, 0]);
/* Pressed twice on the way: two steps, not one and a half */
{ press('start'); frames.shift()(performance.now() + 9999); const was = it.look().yaw; press('right'); frames.shift()(performance.now() + 100); press('right'); while (frames.length) frames.shift()(performance.now() + 9999); near(it.look().yaw, was + 0.96); }
/* P10.25: a run that is seen for the first time grows out of the ground and turns to its place, once. A key on the way leaves it whole. A quick drag swings on, a slow one doesn't. */
{
  let look = null; globalThis.IntersectionObserver = class { constructor(tell) { this.tell = tell; } observe() { look = () => this.tell([{ isIntersecting: true }]); } disconnect() {} }; const step = (ms) => frames.shift()(performance.now() + ms), tall = () => { const x = it.where({ at: [0.5, 1, 0.5] })[1], y = it.where({ at: [0.5, 0, 0.5] })[1]; return y - x; };
  it.show({ ...what, run: 1 }); same(it.look(), START); const full = tall(); look(); step(0); assert.ok(tall() < full / 10 && it.look().yaw < START.yaw - 0.5); step(600); const mid = tall(); assert.ok(mid > full / 10 && mid < full * 1.1); step(9999); same([it.look(), frames.length], [START, 0]); near(tall(), full);
  look = null; it.show({ ...what, run: 1 }); same(look, null); it.show({ ...what, run: 2 }); look(); step(0); key('ArrowLeft'); const now_ = tall(); step(9999); near(tall(), now_); assert.ok(now_ > full / 2 && frames.length === 0);
  it.show({ ...what, run: 4 }); look(); step(0); assert.ok(tall() < full / 10); const half = g.painted; holder.onpointerdown({ ...finger(100, 100), timeStamp: 0 }); assert.ok(g.painted > half && tall() > full / 2); holder.onpointercancel(finger(100, 100)); while (frames.length) step(9999); // a click on the way too: a hill that stays half grown would show a wrong height
  const drag = (ms) => { holder.onpointerdown({ ...finger(100, 100), timeStamp: 0 }); holder.onpointermove({ ...finger(140, 100), timeStamp: 20 }); const was = it.look().yaw; holder.onpointerup({ ...finger(140, 100), timeStamp: 20 + ms }); while (frames.length) step(9999); return it.look().yaw - was; };
  holder.onpointerup({}); // let go without having pressed: nothing happens
  press('start'); step(9999); assert.ok(drag(10) > 0.5); press('start'); step(9999); same(drag(500), 0); still = true; same(drag(10), 0); look = null; it.show({ ...what, run: 3 }); same(look, null); still = false; delete globalThis.IntersectionObserver; it.show({ ...what, run: undefined });
}
press('side'); key('ArrowDown'); const held = it.look(); frames.shift()(performance.now() + 9999); same([it.look(), frames.length], [held, 0]);
still = true; for (const [turn, view] of [['side', SIDE], ['above', ABOVE], ['start', START]]) { press(turn); same(it.look(), view); } press('left'); assert.ok(it.look().yaw < START.yaw); press('right'); near(it.look().yaw, START.yaw); same(frames.length, 0);
/* What is painted: each thing in its colour, at the place that the camera gives, and what is nearer after what is farther */
{
  const V = '122,99,255', W = '244,242,251', G = '168,163,184', at_ = (see, ...p) => see(p).slice(0, 2), found_ = (list, p, r) => list.findIndex(([what, , , way]) => what !== 'text' && way.length === 1 && way[0][2] === r && Math.hypot(way[0][0] - p[0], way[0][1] - p[1]) < 1e-9), up = (view, sc) => camera(view, sc, 800, 400); wide = 800; press('start');
  for (const view of ['start', 'side']) { press(view); const see = up(it.look(), lucky); assert.ok(see([0.5, 1, 0.5])[1] < see([0.5, 0, 0.5])[1]); // higher is higher on the screen
    it.show(what); const did = g.did; for (const [k, d] of did.entries()) if (d[0] === 'text') same(did[k - 1], ['edge', '#000', d[2], []]); // black behind each word
    const sheet = did.findIndex(([w, c, , way]) => w === 'stroke' && c === '#ffa24d' && way.length === 4); same(did[sheet][3], [[0, 0], [1, 0], [1, 1], [0, 1]].map(([x, z]) => at_(see, x, 1.5, z)));
    for (const t of lucky.tries) { const k = found_(did, at_(see, ...t.at), 4); assert.ok(k >= 0); same(did[k][1], 'rgb(' + (t.at[1] > 0 ? V : W) + ')'); }
    const [me, by] = [lucky.tries[3], lucky.tries[4]].map((t) => at_(see, ...t.at)); assert.ok(found_(did, me, 10) > sheet && found_(did, by, 6) > sheet && did.some(([w, , , way]) => w === 'stroke' && JSON.stringify(way) === JSON.stringify([me, by]))); } // the chosen one, its neighbour and the line between them
  /* A try above the sheet is painted after it, so that it doesn't look as if it were below. One under it is not. */
  const sharp = { ...lucky, tries: [{ id: 'a', window: null, at: [0.4, 1.8, 0.4] }, { id: 'b', window: null, at: [0.6, 1.2, 0.6] }], shapes: [], high: 1.8 }; it.show({ ...what, scene: sharp, id: 'none', near: [] }); { const see = up(it.look(), sharp), after = g.did.slice(g.did.findIndex(([w, c, , way]) => w === 'stroke' && c === '#ffa24d' && way.length === 4)); same(sharp.tries.map((t) => found_(after, at_(see, ...t.at), 4) >= 0), [true, false]); }
  /* Ridges: from the back to the front, and only the dots of the chosen window. A ring is violet if the days after it earned, white if not, and grey while nobody knows. */
  const w = (n, chosen, profit, high = 1) => ({ window: n, tries: [[0, high], [2, high + 0.5], [4, -0.5]].map(([v, sharpe]) => ({ params: { p_a: v }, sharpe })), chosen, profit }), hills_ = ridges({ x, list: [w(1, 0, 5), w(2, 2, -5), w(3, 2, 0), w(4, 0, null)] }, 'a'), own = hills_.tries.filter((t) => t.window === 2); press('start'); it.show({ ...what, scene: hills_, id: own[1].id, window: 2, near: [], z: { name: 'Test window', marks: [1, 2, 3, 4].map((n, i) => ({ value: n, at: i / 3, text: 'w' + n })) } });
  const see = up(it.look(), hills_), order = hills_.shapes.filter((q) => q.side > 0).map((q) => [q.window, g.did.findIndex(([k, c, , way]) => k === 'fill' && c.includes(V) && JSON.stringify(way) === JSON.stringify(q.points.map((p) => at_(see, ...p))))]); assert.ok(order.every(([, k]) => k >= 0)); same([...order].sort((a, b) => a[1] - b[1]).map(([n]) => n), [1, 2, 3, 4]);
  same(order.map(([, k]) => g.did[k][1].endsWith(',0.6)')), [false, true, false, false]); // the chosen window is the bright one
  same(hills_.chosen.map((c) => g.did.filter(([k, , wide_, way]) => k === 'stroke' && wide_ === 2.5 && way[0][2] === 7 && Math.hypot(way[0][0] - at_(see, ...c.at)[0], way[0][1] - at_(see, ...c.at)[1]) < 1e-9).map((d) => d[1])), [['rgb(' + V + ')'], ['rgb(' + W + ')'], ['rgb(' + W + ')'], ['rgb(' + G + ')']]);
  same(hills_.tries.filter((t) => found_(g.did, at_(see, ...t.at), 2) >= 0).map((t) => t.window), [2, 2, 2]);
  { const place_ = (n) => g.did.find((d) => d[0] === 'text' && d[2] === 'w' + n)[3], ground = (n) => see([1, 0, (n - 1) / 3]); assert.ok(Math.sign(place_(4)[1] - place_(1)[1]) === Math.sign(ground(4)[1] - ground(1)[1])); } // the first window is at the back
  /* A click on a ridge chooses a try of that window, also if a hidden one behind it is nearer. Beside all of them the nearest counts. */
  press('side'); const plain = up(SIDE, hills_), wall = ridges({ x, list: [w(1, 0, 5, 2), w(2, 0, 5, 3)] }, 'a'), eye = up(SIDE, wall), behind = wall.tries.find((t) => t.window === 1 && t.value === 2), [px, py] = eye(behind.at); it.show({ ...what, scene: wall, window: 1, id: behind.id, near: [] }); picks.length = 0; const tap = (x_, y_) => { holder.onpointerdown(finger(x_ + 10, y_ + 20)); holder.onpointerup(finger(x_ + 10, y_ + 20)); }; tap(px, py); same([picks[0].window, picks[0].value], [2, 2]);
  same([front(SIDE, eye, wall.shapes, px, py), front({ yaw: Math.PI, pitch: 0 }, camera({ yaw: Math.PI, pitch: 0 }, wall, 800, 400), wall.shapes, 400, 200), front(SIDE, eye, wall.shapes, 5, 5), front(SIDE, plain, lucky.shapes, 400, 200)], [2, 1, null, null]); tap(...eye([0.5, 3.6, 0])); same(picks[1].window, 2);
}
/* A picture that isn't laid out yet is left alone */
wide = 0; const count = g.painted; it.paint(); same(g.painted, count);
console.log('OK');
