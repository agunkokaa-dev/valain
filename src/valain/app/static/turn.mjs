/* The 3D picture of the settings (P10.23): a canvas that paints what scene.mjs works out, and the ways to turn it. */
import { ABOVE, SIDE, START, between, camera, front, hit, sorted, tilted } from '/static/scene.mjs';
import { seen, still } from '/static/motion.mjs';

const VIOLET = '122,99,255', WHITE = '244,242,251', GREY = '168,163,184', ORANGE = '#ffa24d', STEP = 0.16, GLIDE = 380, RISE = 1300;
const VIEWS = { left: (v) => tilted(v, -3 * STEP, 0), right: (v) => tilted(v, 3 * STEP, 0), side: () => SIDE, above: () => ABOVE, start: () => START };

/* holder: gets the keys and the mouse, canvas: inside it, buttons: each with the name of a view in data-turn. picked: is called with the try that was clicked, touched: whenever it is turned. */
export function space(holder, canvas, buttons, picked, touched = () => {}) {
  const g = canvas.getContext('2d'); let now = null, view = START, see = null, from = null, gliding = 0, goal = null, grow = 1, risen = null; // goal: where it glides to, grow: how far the hills have grown out of the ground, risen: the run whose hills did
  /* now: { run, scene, x and z: { marks: [{ value, at }], name }, id and window of the chosen try, near: its neighbours } */
  function paint() {
    if (!now || holder.hidden) return; const box = canvas.getBoundingClientRect(), W = Math.floor(box.width), H = Math.floor(box.height), dpr = Math.min(3, globalThis.devicePixelRatio || 1); if (!W || !H) return;
    if (canvas.width !== W * dpr || canvas.height !== H * dpr) { canvas.width = W * dpr; canvas.height = H * dpr; }
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); g.lineJoin = g.lineCap = 'round'; g.font = '13px "IBM Plex Sans", system-ui, sans-serif';
    const { scene } = now, flat_ = camera(view, scene, W, H); see = grow === 1 ? flat_ : ([x, y, z]) => flat_([x, y * grow, z]);
    const way = (points, closed) => { g.beginPath(); for (const p of points) { const [x, y] = see(p); g.lineTo(x, y); } if (closed) g.closePath(); }, line = (points, colour, wide = 1) => { way(points); g.strokeStyle = colour; g.lineWidth = wide; g.stroke(); };
    const flat = (y) => [[0, y, 0], [1, y, 0], [1, y, 1], [0, y, 1]], round = (at, r, colour, ring) => { const [x, y] = see(at); g.beginPath(); g.arc(x, y, r, 0, 7); g[ring ? 'strokeStyle' : 'fillStyle'] = colour; if (ring) { g.lineWidth = ring; g.stroke(); } else g.fill(); };
    const lit = (it) => it.window === null || it.window === undefined || it.window === now.window, tone = (side) => side > 0 ? VIOLET : WHITE;
    const dot = (t, s, foot = 0) => { const [x, , z] = t.at; if (t.window === null) line([[x, foot, z], t.at], 'rgba(' + tone(s) + ',.5)'); round(t.at, t.window === null ? 5 : 2.5, '#000'); round(t.at, t.window === null ? 4 : 2, 'rgb(' + tone(s) + ')'); };
    const side = (s) => {
      for (const it of sorted(view, scene.shapes.filter((q) => q.side === s), (q) => q.base)) {
        way(it.points, true); if (it.line) { g.fillStyle = 'rgba(5,4,10,.6)'; g.fill(); } g.fillStyle = 'rgba(' + tone(s) + ',' + (it.line ? lit(it) ? 0.6 : 0.2 : 0.42) + ')'; g.fill();
        g.strokeStyle = 'rgba(' + tone(s) + ',' + (it.line && !lit(it) ? 0.75 : 0.95) + ')'; g.lineWidth = it.line ? 1.25 : 0.75; g.stroke();
      }
      for (const t of sorted(view, scene.tries.filter((q) => lit(q) && (q.at[1] > 0 ? 1 : -1) === s), (q) => q.at)) dot(t, s);
    };
    side(-1);
    way(flat(0), true); g.fillStyle = 'rgba(24,20,36,.55)'; g.fill(); g.strokeStyle = '#5a5470'; g.lineWidth = 1; g.stroke();
    for (const m of now.x.marks) line([[m.at, 0, 0], [m.at, 0, 1]], '#2b2738'); for (const m of now.z.marks) line([[0, 0, m.at], [1, 0, m.at]], '#2b2738');
    side(1);
    if (scene.luck !== null) { way(flat(scene.luck), true); g.fillStyle = 'rgba(168,163,184,.2)'; g.fill(); g.setLineDash([7, 5]); g.strokeStyle = ORANGE; g.lineWidth = 1.5; g.stroke(); g.setLineDash([]); for (const t of sorted(view, scene.tries.filter((q) => q.at[1] > scene.luck), (q) => q.at)) dot(t, 1, scene.luck); } // what is above the sheet isn't covered by it
    for (const c of scene.chosen) { round(c.at, 7, '#000', 5); round(c.at, 7, 'rgb(' + (c.earned === null ? GREY : c.earned ? VIOLET : WHITE) + ')', 2.5); }
    const it = scene.tries.find((t) => t.id === now.id && t.window === now.window); if (it) {
      for (const n of now.near) { const t = scene.tries.find((q) => q.id === n && q.window === now.window); line([it.at, t.at], 'rgba(255,255,255,.75)', 1.25); round(t.at, 6, '#fff', 1.25); }
      line([[it.at[0], 0, it.at[2]], it.at], '#fff', 1.5); round(it.at, 10, '#fff', 2);
    }
    words(W);
  }
  /* The numbers stand at the sides of the ground that are nearer, and the heights at the corner farthest left */
  function words(W) {
    const { scene, x, z } = now, near = (a, b) => see(a)[2] >= see(b)[2], put = (text, at, colour = '#a8a3b8', [dx, dy] = [0, 0], align = 'center') => { const [px, py] = see(at); g.textAlign = align; g.fillStyle = colour; const half = g.measureText(text).width, left = align === 'center' ? half / 2 : align === 'right' ? half : 0; const where = [Math.max(left + 2, Math.min(W - 2 - half + left, px + dx)), py + dy]; g.strokeStyle = '#000'; g.lineWidth = 4; g.strokeText(text, ...where); g.fillText(text, ...where); }; // black around it, because a skin can hang behind it
    const front = near([0.5, 0, 1], [0.5, 0, 0]) ? 1 : 0, beside = near([1, 0, 0.5], [0, 0, 0.5]) ? 1 : 0, foot = view.pitch < 0.12 ? scene.low : 0, [ox, oy] = see([0.5, foot, 0.5]), out = (at, by) => { const [px, py] = see(at), dx = px - ox, dy = py - oy + 1e-3, far = Math.hypot(dx, dy); return [dx / far * by, dy / far * by + 5]; }; // from the side the numbers go below what hangs under the ground
    const name = (text, at) => { const [dx, dy] = out(at, 40); put(text, at, '#f4f2fb', [dx, dy], Math.abs(dx) < 16 ? 'center' : dx > 0 ? 'left' : 'right'); };
    const edge = Math.abs(Math.sin(view.yaw)), alongX = edge < 0.93, alongZ = view.pitch > 0.12 || edge > 0.35; // a side that is seen from its end has no room for numbers
    const row = (marks, place, by) => { let last = null; for (const m of marks) { const at = place(m), [px, py] = see(at); if (last && Math.hypot(px - last[0], (py - last[1]) * 1.4) < 8 + g.measureText(m.text).width) continue; last = [px, py]; put(m.text, at, undefined, by); } }; // a number without room is left out
    if (alongX) { row(x.marks, (m) => [m.at, foot, front], out([0.5, foot, front], 20)); name(x.name, [0.5, foot, front]); }
    if (alongZ) { row(z.marks, (m) => [beside, foot, m.at], out([beside, foot, 0.5], 20)); name(z.name, [beside, foot, 0.5]); }
    if (view.pitch < 1.35) { const corner = [[0, 0], [0, 1], [1, 0], [1, 1]].reduce((a, b) => see([b[0], 0, b[1]])[0] < see([a[0], 0, a[1]])[0] ? b : a); for (const m of now.y) put(m.text, [corner[0], m.value, corner[1]], undefined, [-8, 4], 'right'); const [a, b] = [scene.low, scene.high].map((y) => see([corner[0], y, corner[1]])); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.strokeStyle = '#5a5470'; g.lineWidth = 1; g.stroke(); }
    if (scene.luck !== null) put(now.said, [0.5, scene.luck, 0], ORANGE, [0, -7]);
  }
  function go(to) {
    halt(); touched(); const start = view, began = performance.now(), mine = ++gliding; if (still()) { view = to; paint(); return; }
    goal = to;
    const frame = (time) => { if (mine !== gliding) return; const t = Math.max(0, Math.min(1, (time - began) / GLIDE)); view = between(start, to, t); paint(); if (t < 1) requestAnimationFrame(frame); else goal = null; }; requestAnimationFrame(frame);
  }
  /* A run is seen for the first time: its hills grow while it turns to where it stays */
  function rise() {
    if (!now || holder.hidden) return; halt(); const began = performance.now(), mine = gliding; goal = START;
    const frame = (time) => { if (mine !== gliding) return; const t = Math.max(0, Math.min(1, (time - began) / RISE)), left = (1 - t) ** 3; grow = 1 - left; view = left ? tilted(START, -0.75 * left, -0.16 * left) : START; paint(); if (t < 1) requestAnimationFrame(frame); else goal = null; }; requestAnimationFrame(frame);
  }
  const halt = () => { gliding += 1; goal = null; grow = 1; }, at = (e) => { const b = canvas.getBoundingClientRect(); return [e.clientX - b.x, e.clientY - b.y]; };
  holder.onpointerdown = (e) => { if (e.button || from) return; const half = grow < 1; halt(); if (half) paint(); from = { id: e.pointerId, x: e.clientX, y: e.clientY, view, moved: false, spin: 0, last: e.clientX, time: e.timeStamp }; holder.setPointerCapture?.(e.pointerId); };
  holder.onpointermove = (e) => { if (from?.id !== e.pointerId || !from) return; const dx = e.clientX - from.x, dy = e.clientY - from.y; from.moved ||= Math.hypot(dx, dy) > 4; if (from.moved) { touched(); view = tilted(from.view, dx * 0.008, dy * 0.006); paint(); } from.spin = (e.clientX - from.last) / Math.max(1, e.timeStamp - from.time); from.last = e.clientX; from.time = e.timeStamp; };
  holder.onpointerup = (e) => { if (from?.id !== e.pointerId) return; const was = from; from = null; if (!was) return; if (was.moved && !still() && e.timeStamp - was.time < 60 && Math.abs(was.spin) > 0.15) { go(tilted(view, Math.max(-1, Math.min(1, was.spin * 0.6)), 0)); return; } if (was.moved || !see) return; const there = front(view, see, now.scene.shapes, ...at(e)); picked(hit(see, now.scene.tries.filter((t) => there === null || t.window === there), ...at(e))); }; // a ridge hides what is behind it
  holder.onpointercancel = (e) => { if (from?.id === e.pointerId) from = null; };
  holder.onkeydown = (e) => { const [right, down] = { ArrowLeft: [-STEP, 0], ArrowRight: [STEP, 0], ArrowUp: [0, -STEP], ArrowDown: [0, STEP] }[e.key] ?? []; if (right === undefined || e.ctrlKey || e.metaKey || e.altKey) return; e.preventDefault(); halt(); touched(); view = tilted(view, right, down); paint(); };
  for (const b of buttons) b.onclick = () => go(VIEWS[b.dataset.turn](goal ?? view)); // pressed again on the way: from where it goes to
  addEventListener('resize', paint);
  return { show(what) { now = what; if (what.run !== risen) { risen = what.run; halt(); view = START; seen(holder, rise); } paint(); }, paint, look: () => view, where: (t) => see(t.at) };
}
