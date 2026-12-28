/* The settings in 3D (P10.23): places, shapes and turning. Nothing here touches a page, so node can test it.
   A place is [x, height, z]: x and z from 0 to 1 on the ground, z = 0 at the back, and the height is a saved yearly Sharpe ratio. Nothing is averaged or smoothed. */
export const APART = 0.3; // two settings farther apart than this share of the ground's width aren't joined
export const START = { yaw: -0.62, pitch: 0.46 }, SIDE = { yaw: 0, pitch: 0 }, ABOVE = { yaw: 0, pitch: Math.PI / 2 };
const HIGH = 0.6, WIDE = 1.7; // from the lowest to the highest, and from left to right, against the depth of the ground

/* ---------- shapes ---------- */

/* The part of a shape on one side of 0 (1: above, -1: below), with new corners where it passes 0. Nothing if none of it is there. */
export function cut(points, side) {
  const out = [];
  points.forEach((b, i) => {
    const a = points.at(i - 1), t = a[1] / (a[1] - b[1]);
    if (a[1] * b[1] < 0) out.push([a[0] + (b[0] - a[0]) * t, 0, a[2] + (b[2] - a[2]) * t]);
    if (b[1] * side >= 0) out.push(b);
  });
  return out.some((p) => p[1] !== 0) ? out : [];
}

/* Which settings are joined to a skin, three and three: the triangles with no other setting inside the circle around them (Delaunay), and no edge longer than the limit.
   shortcut: tries all triangles, fine for some hundreds of tries; more would need a sweep. */
export function skin(spots, limit = APART) {
  // settings on a grid lie on one circle by fours: moved by a hair, each square is cut only once
  const at = spots.map(([x, z], i) => [x + 1e-7 * Math.sin(12.9898 * (i + 1)), z + 1e-7 * Math.sin(78.233 * (i + 1))]), out = [];
  const joined = spots.map(([x, z], i) => spots.flatMap(([u, w], k) => k > i && Math.hypot(x - u, z - w) <= limit ? [k] : []));
  joined.forEach((near, a) => { for (const b of near) for (const c of joined[b]) if (near.includes(c)) {
    const [ax, az] = at[a], [bx, bz] = [at[b][0] - ax, at[b][1] - az], [cx, cz] = [at[c][0] - ax, at[c][1] - az], d = 2 * (bx * cz - bz * cx); if (Math.abs(d) < 1e-5) continue; // three in a row have no surface
    const ux = (cz * (bx * bx + bz * bz) - bz * (cx * cx + cz * cz)) / d, uz = (bx * (cx * cx + cz * cz) - cx * (bx * bx + bz * bz)) / d, r = ux * ux + uz * uz;
    if (at.every(([x, z], i) => i === a || i === b || i === c || (x - ax - ux) ** 2 + (z - az - uz) ** 2 >= r)) out.push([a, b, c]);
  } });
  return out;
}

const sides = (points, more) => [1, -1].map((side) => ({ side, points: cut(points, side), ...more })).filter((s) => s.points.length);
const range = (all) => ({ low: Math.min(0, ...all), high: Math.max(0, ...all) });

/* Two tuned values: they are the ground. dots: of laid() in tries.mjs. luck: the luck line, null if these tries have none. */
export function landscape(dots, luck) {
  const tries = dots.map((d) => ({ at: [d.x, d.sharpe, d.y], id: JSON.stringify(d.params), window: null }));
  const shapes = skin(dots.map((d) => [d.x, d.y])).flatMap((t) => sides(t.map((i) => tries[i].at), { base: [0, 1, 2].map((k) => k === 1 ? 0 : t.reduce((s, i) => s + tries[i].at[k], 0) / 3) }));
  return { ...range([...dots.map((d) => d.sharpe), ...(luck === null ? [] : [luck])]), shapes, tries, chosen: [], luck };
}
/* One tuned value: a ridge for each test window, the first at the back. found: of rows() in tries.mjs, name: of that value. */
export function ridges({ list, x }, name) {
  const tries = [], shapes = [], chosen = [];
  list.forEach((w, i) => {
    const z = list.length > 1 ? i / (list.length - 1) : 0.5, own = w.tries.map((t) => ({ at: [x(t.params['p_' + name]), t.sharpe, z], id: JSON.stringify(t.params), value: t.params['p_' + name], window: w.window })).sort((a, b) => a.at[0] - b.at[0]);
    if (!own.length) return; tries.push(...own);
    const line = own.map((t) => t.at); shapes.push(...sides([[line[0][0], 0, z], ...line, [line.at(-1)[0], 0, z]], { base: [0.5, 0, z], window: w.window, line }));
    const it = own.find((t) => t.value === w.chosen); if (it) chosen.push({ ...it, earned: w.profit === null ? null : w.profit > 0 });
  });
  return { ...range(tries.map((t) => t.at[1])), shapes, tries, chosen, luck: null };
}

/* ---------- turning ---------- */

/* Seen from the front: to the right, down, and how near it is. pitch: 0 from the side, a right angle from above. */
export function turned({ yaw, pitch }, [x, y, z]) {
  const a = (x - 0.5) * Math.cos(yaw) + (z - 0.5) * Math.sin(yaw), b = (z - 0.5) * Math.cos(yaw) - (x - 0.5) * Math.sin(yaw);
  return [a, b * Math.sin(pitch) - y * Math.cos(pitch), b * Math.cos(pitch) + y * Math.sin(pitch)];
}
export const tilted = ({ yaw, pitch }, right, down) => ({ yaw: Math.atan2(Math.sin(yaw + right), Math.cos(yaw + right)), pitch: Math.max(0, Math.min(Math.PI / 2, pitch + down)) });
/* On the way from one view to another, the short way round: t from 0 to 1 */
export function between(a, b, t) {
  const ease = t * t * (3 - 2 * t), way = Math.atan2(Math.sin(b.yaw - a.yaw), Math.cos(b.yaw - a.yaw));
  return t >= 1 ? b : { yaw: a.yaw + way * ease, pitch: a.pitch + (b.pitch - a.pitch) * ease };
}
/* Where a place is in a picture so wide and high, with room for the words around it. No perspective: the same height has the same length everywhere. */
export function camera(view, { low, high }, width, height, room = 52) {
  const tall = HIGH / (high - low || 1), up = ([x, y, z]) => turned(view, [(x - 0.5) * WIDE + 0.5, y * tall, z]), corners = [0, 1].flatMap((x) => [0, 1].flatMap((z) => [low, high].map((y) => up([x, y, z]))));
  const [left, right] = [Math.min, Math.max].map((f) => f(...corners.map((c) => c[0]))), [top, down] = [Math.min, Math.max].map((f) => f(...corners.map((c) => c[1])));
  const size = Math.max(1, Math.min((width - 2 * room) / (right - left), (height - 2 * room) / (down - top)));
  return (place) => { const [a, b, near] = up(place); return [width / 2 + (a - (left + right) / 2) * size, height / 2 + (b - (top + down) / 2) * size, near]; };
}
/* From far to near, by where it stands on the ground */
export const sorted = (view, list, base) => list.map((it) => [it, turned(view, base(it))[2]]).sort((a, b) => a[1] - b[1]).map(([it]) => it);
/* The try nearest to a click. Of two at the same spot the one in front. */
export function hit(see, tries, px, py) {
  let best = null, far = Infinity, near = -Infinity;
  for (const t of tries) { const [x, y, z] = see(t.at), d = Math.hypot(x - px, y - py); if (d < far - 1e-6 || (d < far + 1e-6 && z > near)) [best, far, near] = [t, d, z]; }
  return best;
}
