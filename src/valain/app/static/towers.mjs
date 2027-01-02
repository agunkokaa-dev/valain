/* The last 24 hours in 3D (P10.34): one tower for every five minutes, twelve side by side for each hour, the last hour in front. The higher, the more was traded, violet where more was bought and white where more was sold.
   towers() and faces() work out the places and touch no page, so node can test them. city() paints them. It turns with scene.mjs, like the settings in 3D. */
import { still } from '/static/motion.mjs';
import { ABOVE, between, camera, tilted } from '/static/scene.mjs';

export const VIEW = { yaw: -0.5, pitch: 0.52 };
const HOURS = 24, EACH = 12, THIN = 0.12, STEP = 0.16, GLIDE = 420, RISE = 1100, VIOLET = [122, 99, 255], WHITE = [244, 242, 251], GREY = [92, 86, 112];
const VIEWS = { left: (v) => tilted(v, -3 * STEP, 0), right: (v) => tilted(v, 3 * STEP, 0), above: () => ABOVE, start: () => VIEW };

/* line: of push() in briefing.mjs, 288 times five minutes. x and z: from 0 to 1 on the ground, the first hour at the back. high: dollars traded, net: bought minus sold as a share of it */
export const towers = (line) => line.map(({ t, bought, sold }, i) => {
  const x = i % EACH, hour = Math.floor(i / EACH), high = bought + sold;
  return { i, t, hour, high, bought, sold, net: high ? (bought - sold) / high : 0, x: [(x + THIN) / EACH, (x + 1 - THIN) / EACH], z: [(hour + THIN) / HOURS, (hour + 1 - THIN) / HOURS] };
});
/* What is seen of a tower: its roof, and the two walls that are nearer. Each with its corners and how much light it gets. */
export function faces({ x: [a, b], z: [c, d], high }, { yaw }) {
  const wall = (p, q) => [[p[0], 0, p[1]], [q[0], 0, q[1]], [q[0], high, q[1]], [p[0], high, p[1]]], x = Math.sin(yaw) < 0 ? b : a, z = Math.cos(yaw) > 0 ? d : c;
  return [{ light: 0.62, points: wall([x, c], [x, d]) }, { light: 0.8, points: wall([a, z], [b, z]) }, { light: 1, points: [[a, high, c], [b, high, c], [b, high, d], [a, high, d]] }];
}
/* From far to near: row after row, and in each row tower after tower. Towers stand on a grid, so none that comes later can hide behind one before it. */
export const behind = ({ yaw }, list) => { const z = Math.cos(yaw) > 0 ? 1 : -1, x = Math.sin(yaw) < 0 ? 1 : -1; return [...list].sort((a, b) => z * (a.hour - b.hour) || x * (a.i - b.i)); };
const mix = (a, b, p) => a.map((v, i) => v + (b[i] - v) * p), ink = (c, light, clear) => 'rgba(' + c.map((v) => Math.round(v * light)).join() + ',' + clear + ')';

/* holder gets the mouse and the keys, buttons: each with a view in data-turn. picked: is called with a tower under the mouse, or null */
export function city(holder, canvas, buttons, picked) {
  const g = canvas.getContext('2d'); let list = [], names = [], view = VIEW, see = null, lit = HOURS - 1, over = null, grown = 1, going = 0, goal = null, from = null, far = 0;
  function paint() {
    if (holder.hidden || !list.length) return; const box = canvas.getBoundingClientRect(), W = Math.floor(box.width), H = Math.floor(box.height), dpr = Math.min(3, globalThis.devicePixelRatio || 1); if (!W || !H) return;
    if (canvas.width !== W * dpr || canvas.height !== H * dpr) { canvas.width = W * dpr; canvas.height = H * dpr; }
    const top = Math.max(...list.map((t) => t.high), 1); see = camera(view, { low: 0, high: top }, W, H, W < 500 ? 34 : 38); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); g.lineJoin = 'round';
    const shape = (points, fill, edge) => { g.beginPath(); for (const p of points) { const [x, y] = see(p); g.lineTo(x, y); } g.closePath(); if (fill) { g.fillStyle = fill; g.fill(); } if (edge) { g.strokeStyle = edge; g.lineWidth = 1; g.stroke(); } };
    shape([[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]], '#0c0a12', '#2f2b3b'); shape([[0, 0, lit / HOURS], [1, 0, lit / HOURS], [1, 0, (lit + 1) / HOURS], [0, 0, (lit + 1) / HOURS]], '#2a2057');
    for (const t of behind(view, list)) {
      const on = t.hour === lit, colour = mix(GREY, t.net < 0 ? WHITE : VIOLET, Math.min(1, 0.25 + Math.abs(t.net) * 3)), wait = Math.min(1, Math.max(0, grown * 1.6 - 0.6 * (1 - t.hour / HOURS)));
      for (const f of faces({ ...t, high: t.high * wait }, view)) shape(f.points, ink(colour, f.light * (on ? 1 : 0.5), 1), t.i === over ? '#fff' : null);
    }
    g.font = '13px "IBM Plex Sans", system-ui, sans-serif'; const side = see([1, 0, 0.5])[0] > see([0, 0, 0.5])[0] ? 1 : 0, put = (text, at, dx, dy, align, colour = '#aaa6bb') => { const [x, y] = see(at); g.textAlign = align; g.fillStyle = colour; g.strokeStyle = '#000'; g.lineWidth = 4; const wide = g.measureText(text).width, left = align === 'right' ? wide : align === 'center' ? wide / 2 : 0, to = Math.max(left + 2, Math.min(W - 2 - wide + left, x + dx)); g.strokeText(text, to, y + dy); g.fillText(text, to, y + dy); };
    if (Math.cos(view.yaw) > 0.3) for (const [text, z] of names) put(W < 500 ? text.replace(' hours', ' h') : text, [side, 0, z], side ? 10 : -10, 5, side ? 'left' : 'right', z > 0.95 ? '#f4f2fb' : undefined);
  }
  const stop = () => { cancelAnimationFrame(going); going = 0; };
  function glide(to, time, growing = false) {
    stop(); goal = to; const a = view, began = performance.now(); if (still()) { view = to; grown = 1; paint(); return; }
    const step = (now) => { const p = Math.min(1, Math.max(0, now - began) / time); view = between(a, to, p); if (growing) grown = 1 - (1 - p) ** 3; paint(); going = p < 1 ? requestAnimationFrame(step) : 0; }; going = requestAnimationFrame(step);
  }
  /* The tower in front of all that are drawn under the mouse */
  const hit = (px, py) => see && behind(view, list).findLast((t) => faces(t, view).some(({ points }) => points.map(see).reduce((inside, [x, y], i, all) => { const [u, w] = all.at(i - 1); return y > py !== w > py && px < x + (py - y) / (w - y) * (u - x) ? !inside : inside; }, false))) || null;
  const at = (e) => { const b = canvas.getBoundingClientRect(); return [e.clientX - b.x, e.clientY - b.y]; }, point = (t) => { if ((t?.i ?? null) === over) return; over = t?.i ?? null; paint(); picked(t); };
  canvas.onpointerdown = (e) => { stop(); grown = 1; from = [e.clientX, e.clientY]; far = 0; canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = (e) => { if (!from) { point(hit(...at(e))); return; } const dx = e.clientX - from[0], dy = e.clientY - from[1]; from = [e.clientX, e.clientY]; far += Math.abs(dx) + Math.abs(dy); if (far > 4) { view = tilted(view, dx * 0.008, e.pointerType === 'touch' ? 0 : dy * 0.006); paint(); } };
  canvas.onpointerup = (e) => { from = null; if (far <= 4) point(hit(...at(e))); };
  canvas.onpointercancel = () => { from = null; }; canvas.onpointerleave = () => { if (!from) point(null); };
  holder.onkeydown = (e) => { const by = { ArrowLeft: [-STEP, 0], ArrowRight: [STEP, 0], ArrowUp: [0, STEP], ArrowDown: [0, -STEP] }[e.key]; if (!by) return; e.preventDefault(); stop(); grown = 1; view = tilted(view, ...by); paint(); };
  for (const b of buttons) b.onclick = () => { grown = 1; glide(VIEWS[b.dataset.turn](going && goal ? goal : view), GLIDE); };
  return {
    /* marks: [words, z] beside the ground. fresh: the towers grow out of it */
    show(line, marks, fresh) { list = towers(line); names = marks; if (fresh) { view = { yaw: VIEW.yaw - 0.7, pitch: VIEW.pitch - 0.2 }; glide(VIEW, RISE, true); } else if (!going) paint(); },
    light(hour) { if (hour !== lit) { lit = hour; if (!going) paint(); } }, paint, clear() { stop(); list = []; g.clearRect(0, 0, canvas.width, canvas.height); },
  };
}
