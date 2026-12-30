/* P10.34: the last 24 hours in 3D, without a page: where each tower stands, how high it is, and which one hides which. Run by test_briefing_page.py. Prints OK, or fails with the first thing that is wrong. */
import assert from 'node:assert/strict';
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [folder, tmp] = process.argv.slice(2), there = join(tmp, 'static'); mkdirSync(there);
for (const name of readdirSync(folder)) if (name.endsWith('.mjs')) writeFileSync(join(there, name), readFileSync(join(folder, name), 'utf8').replace(/(['"])\/static\//g, '$1./'));
const { behind, faces, towers } = await import(pathToFileURL(join(there, 'towers.mjs')));
let seed = 34; const random = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
const line = Array.from({ length: 288 }, (_, i) => ({ t: i * 300e3, move: 0, bought: i === 7 ? 0 : 100 + 900 * random(), sold: i === 7 ? 0 : 100 + 900 * random() })), list = towers(line);

/* Twelve towers for each of 24 hours, the last hour in front, and none touches another */
assert.equal(list.length, 288);
list.forEach((t, i) => {
  assert.deepEqual([t.hour, t.t, t.high], [Math.floor(i / 12), line[i].t, line[i].bought + line[i].sold]); assert.ok(i === 7 ? t.net === 0 : Math.abs(t.net * t.high - (line[i].bought - line[i].sold)) < 1e-9);
  assert.ok(t.x[0] > i % 12 / 12 && t.x[1] < (i % 12 + 1) / 12 && t.z[0] > t.hour / 24 && t.z[1] < (t.hour + 1) / 24);
});

/* From any side: what is painted later is never behind what was painted before. A ray goes from a roof towards the eye, and each tower that it meets must come later. The measures are those of camera() in scene.mjs. */
const WIDE = 1.7, HIGH = .6, top = Math.max(...list.map((t) => t.high)), box = (t) => [[(t.x[0] - .5) * WIDE, (t.x[1] - .5) * WIDE], [0, t.high / top * HIGH], [t.z[0] - .5, t.z[1] - .5]];
let met = 0;
for (let turn = 0; turn < 40; turn += 1) {
  const view = { yaw: (random() - .5) * 2 * Math.PI, pitch: .05 + random() * 1.4 }, eye = [-Math.sin(view.yaw) * Math.cos(view.pitch), Math.sin(view.pitch), Math.cos(view.yaw) * Math.cos(view.pitch)], order = behind(view, list), at = new Map(order.map((t, i) => [t.i, i])); assert.equal(at.size, 288);
  for (let k = 0; k < 40; k += 1) {
    const from = list[Math.floor(random() * 288)], b = box(from), point = [b[0][0] + random() * (b[0][1] - b[0][0]), b[1][1], b[2][0] + random() * (b[2][1] - b[2][0])];
    for (const other of list) {
      if (other === from) continue; let near = 1e-9, far = Infinity; box(other).forEach(([low, high], axis) => { const [p, q] = [(low - point[axis]) / eye[axis], (high - point[axis]) / eye[axis]]; near = Math.max(near, Math.min(p, q)); far = Math.min(far, Math.max(p, q)); });
      if (near < far) { met += 1; assert.ok(at.get(other.i) > at.get(from.i), 'tower ' + other.i + ' hides ' + from.i + ' and is painted before it'); }
    }
  }
  /* The two walls that are painted are the ones that look at the eye */
  const [across, along, roof] = faces(list[100], view), t = list[100]; assert.equal(across.points[0][0], eye[0] > 0 ? t.x[1] : t.x[0]); assert.equal(along.points[0][2], eye[2] > 0 ? t.z[1] : t.z[0]); assert.ok(roof.points.every((p) => p[1] === t.high));
}
assert.ok(met > 300, 'the rays met only ' + met);
console.log('OK');
