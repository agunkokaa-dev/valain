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
   One setting after the other is added (Bowyer and Watson): the triangles whose circle holds it go, and their outline is joined to it. The three last places are far outside, so that the first setting has a triangle around it. */
export function skin(spots, limit = APART) {
  const n = spots.length, FAR = 1e5, at = spots.map(([x, z], i) => [x + 1e-7 * Math.sin(12.9898 * (i + 1)), z + 1e-7 * Math.sin(78.233 * (i + 1))]).concat([[-FAR, -FAR], [FAR, -FAR], [0, FAR]]); // settings on a grid lie on one circle by fours: moved by a hair, each square is cut only once
  const inside = (of, [x, z]) => { const [a, b, c] = of.map((k) => [at[k][0] - x, at[k][1] - z]), far = ([u, w]) => u * u + w * w, over = ([u, w], [v, q]) => u * q - w * v; return far(a) * over(b, c) - far(b) * over(a, c) + far(c) * over(a, b) > 0; }; // the corners go round to the left
  let all = [[n, n + 1, n + 2]];
  for (let i = 0; i < n; i += 1) {
    const kept = [], rim = new Map();
    for (const t of all) {
      if (!inside(t, at[i])) { kept.push(t); continue; }
      const [a, b, c] = t; for (const e of [[a, b], [b, c], [c, a]]) { const key = Math.min(...e) + ' ' + Math.max(...e); if (!rim.delete(key)) rim.set(key, e); } // an edge of two of them is inside
    }
    all = kept; for (const e of rim.values()) all.push([...e, i]);
  }
  const near = (a, b) => Math.hypot(spots[a][0] - spots[b][0], spots[a][1] - spots[b][1]) <= limit;
  const wide = (a, b) => Math.hypot(at[a][0] - at[b][0], at[a][1] - at[b][1]), flat = ([a, b, c]) => Math.abs((at[b][0] - at[a][0]) * (at[c][1] - at[a][1]) - (at[b][1] - at[a][1]) * (at[c][0] - at[a][0])) < 1e-3 * Math.max(wide(a, b), wide(b, c), wide(a, c)) ** 2 + 1e-12; // three in a row, or in one place, have no surface
  return all.filter((t) => Math.max(...t) < n && !flat(t) && near(t[0], t[1]) && near(t[1], t[2]) && near(t[0], t[2])).map((t) => t.sort((a, b) => a - b)).sort((s, t) => s[0] - t[0] || s[1] - t[1] || s[2] - t[2]);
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
/* The window whose ridge is seen at a place of the picture, or null: of those whose outline holds it the one in front */
export function front(view, see, shapes, px, py) {
  const holds = ({ points }) => points.map(see).reduce((inside, [x, y], i, all) => { const [u, w] = all.at(i - 1); return y > py !== w > py && px < x + (py - y) / (w - y) * (u - x) ? !inside : inside; }, false);
  return sorted(view, shapes.filter((s) => s.window !== undefined && holds(s)), (s) => s.base).at(-1)?.window ?? null;
}
/* The try nearest to a click. Of two at the same spot the one in front. */
export function hit(see, tries, px, py) {
  let best = null, far = Infinity, near = -Infinity;
  for (const t of tries) { const [x, y, z] = see(t.at), d = Math.hypot(x - px, y - py); if (d < far - 1e-6 || (d < far + 1e-6 && z > near)) [best, far, near] = [t, d, z]; }
  return best;
}
