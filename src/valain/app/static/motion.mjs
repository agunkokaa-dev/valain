/* Movement (P10.25), with the browser's own Element.animate. The page is always complete underneath: if nothing moves, because somebody asked their system for less motion, nothing is missing. */
import { money } from '/static/runs.mjs';

export const still = () => Boolean(globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches);
export const move = (e, frames, time = 380, wait = 0) => { if (!still()) e?.animate?.(frames, { duration: time, delay: wait, easing: 'cubic-bezier(.22,.8,.24,1)', fill: 'backwards' }); };

/* Once, when this part comes into view. Asked again before that, only the last one counts. */
const eyes = new WeakMap();
export function seen(box, play) {
  if (still() || !globalThis.IntersectionObserver) return;
  const eye = new IntersectionObserver((found) => { if (found.some((f) => f.isIntersecting)) { eye.disconnect(); play(); } }); eyes.get(box)?.disconnect(); eyes.set(box, eye); eye.observe(box);
}
/* The page opens: its parts rise one after the other */
export function rise() {
  if (still()) return; [...document.querySelectorAll('.name, .card')].filter((e) => { const b = e.getBoundingClientRect(); return b.height && b.top < innerHeight; }).slice(0, 7).forEach((e, i) => move(e, [{ opacity: 0, transform: 'translateY(12px)' }, { opacity: 1, transform: 'none' }], 340, i * 45));
}

/* A figure on its way from one text to another, p from 0 to 1. What isn't a number changes at once. */
const number = (text) => { const m = /^([+−]?)(\d[\d,]*)(\.\d+)?(%?)$/.exec(text); return m && { v: (m[1] === '−' ? -1 : 1) * Number(m[2].replaceAll(',', '') + (m[3] ?? '')), digits: (m[3] ?? '.').length - 1, end: m[4] }; };
export function partway(from, to, p) {
  const a = number(from), b = number(to); if (!a || !b || a.end !== b.end || p >= 1) return to;
  const v = a.v + (b.v - a.v) * p; return b.digits === 2 && !b.end ? money(v) : v.toLocaleString('en-US', { minimumFractionDigits: b.digits, maximumFractionDigits: b.digits }).replace('-', '−') + b.end;
}
/* Draws the figures of a list anew. Each runs from its old number to the new one. */
export function rolled(box, draw) {
  if (still()) { draw(); return; }
  const told = () => [...box.querySelectorAll('dd')].map((d) => d.firstChild), old = told().map((t) => t.data); draw();
  told().forEach((t, i) => {
    const from = old[i], to = t.data, began = performance.now(); if (from === undefined || from === to) return;
    const step = (now) => { const p = Math.min(1, Math.max(0, now - began) / 420); t.data = partway(from, to, 1 - (1 - p) ** 3); if (p < 1 && t.isConnected) requestAnimationFrame(step); }; step(began); setTimeout(() => { t.data = to; }, 700); // the right one is there also if the browser stops drawing
  });
}
const lengths = (box) => [...box.querySelectorAll('.way i')].map((bar) => ({ bar, name: bar.parentNode.parentNode.querySelector('.who').textContent, at: { left: bar.style.left, width: bar.style.width } }));
const grow = (box, old) => lengths(box).forEach(({ bar, name, at }, i) => { const was = old.get(name); if (was?.left !== at.left || was.width !== at.width) move(bar, [was ?? { left: bar.className === 'lost' ? 'calc(' + at.left + ' + ' + at.width + ')' : at.left, width: 0 }, at], 420, was ? 0 : Math.min(300, i * 25)); });
/* Bars grow from 0 when they are seen */
export const appear = (box) => seen(box, () => grow(box, new Map()));
/* Draws bars anew. Each grows from the length it had, a new one from 0. The first ones wait until they are seen. */
export function grown(box, draw) {
  if (still()) { draw(); return; }
  const old = new Map(lengths(box).map((b) => [b.name, b.at])); draw(); if (old.size) grow(box, old); else appear(box);
}
/* The dots of piles() fall when they are seen: the random rules first, from above, then Claude's ideas from below. What is said about them stands there from the start. */
export function dropped(box) {
  seen(box, () => {
    const fall = (cls, from, wait, each) => [...box.querySelectorAll('path.' + cls)].forEach((e, i) => move(e, [{ transform: 'translateY(' + from + 'px)', opacity: 0 }, { transform: 'none', opacity: 1 }], 520, wait + i * each));
    fall('grey', -600, 150, 11); fall('claude', 600, 1150, 28); for (const e of box.querySelectorAll('.hole, .me, .this, .this-word')) move(e, [{ opacity: 0 }, { opacity: 1 }], 400, 1900);
  });
}
