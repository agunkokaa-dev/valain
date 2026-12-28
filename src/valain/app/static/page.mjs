/* What the pages share (P10.18): their parts, made one by one. Text goes in as text only, never as HTML. */
import { piled } from '/static/chance.mjs';
import { count, money } from '/static/runs.mjs';

export const $ = (id) => document.getElementById(id);
export const make = (tag, cls, ...inside) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...inside); return e; };
export const button = (cls, text, does) => { const b = make('button', cls, text); b.type = 'button'; b.onclick = does; return b; };
export const show = (id, on) => { $(id).hidden = !on; };
export const say = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };
export const ended = (text) => /[.?!]$/.test(text) ? text : text + '.';
export const pc = (v) => (v * 100).toFixed(2) + '%';
export const clock = (t) => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) + ', ' + new Date(t).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });

/* lost: nobody answered, so it is worth asking again */
export async function ask(url, how) {
  try { return await (await fetch(url, how)).json(); } catch { return { lost: true, error: 'The Valain app doesn’t answer. Is its window still open?' }; }
}

/* Put in only what is new, so that a run that goes on takes no focus away and closes no list */
export function fill(box, list, build) {
  const text = JSON.stringify(list), at = box.contains(document.activeElement) && document.activeElement.getAttribute('href');
  if (box.dataset.shown === text) return;
  box.dataset.shown = text; box.replaceChildren(...list.map(build)); if (at) box.querySelector('[href="' + CSS.escape(at) + '"]')?.focus();
}
export const figures = (list) => list.map(([k, v]) => make('div', '', make('dt', '', k), make('dd', '', v)));

/* The lines of a picture, with their words at the right. at: 0 at the top, 1 at the bottom */
export const lines = (marks) => marks.flatMap(({ at, text, zero }) => {
  const l = make('i', zero ? 'rule zero' : 'rule'), s = make('span', 'mark', text); l.style.top = s.style.top = pc(at); return [l, s];
});
/* A picture of 1000 by 1000 that is stretched over its place, so it needs no size. It is a few long paths and not one part for each trade or day: each [class, d]. */
export function picture(label, paths) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  for (const [k, v] of [['viewBox', '0 0 1000 1000'], ['preserveAspectRatio', 'none'], ...(label ? [['role', 'img'], ['aria-label', label]] : [['aria-hidden', 'true']])]) svg.setAttribute(k, v);
  for (const [cls, d] of paths) if (d) { const p = document.createElementNS(svg.namespaceURI, 'path'); p.setAttribute('class', cls); p.setAttribute('d', d); svg.append(p); }
  return svg;
}
/* Rows of [name, USDT, more], each with its bar on one common scale around 0 */
export function bars(list, build = (...inside) => make('div', '', ...inside)) {
  const all = list.map(([, v]) => v), low = Math.min(0, ...all), wide = Math.max(0, ...all) - low || 1;
  return list.map(([name, v, more, ...rest]) => { const bar = make('span', 'way', make('i', v > 0 ? 'won' : 'lost')), one = bar.firstChild.style; one.left = pc((Math.min(v, 0) - low) / wide); one.width = pc(Math.abs(v) / wide); return build(make('span', name === 'After real costs' ? 'who much' : 'who', name), make('span', 'much', money(v)), bar, make('span', 'soft', more ?? ''), ...rest); });
}
/* Dots piled up by result (P10.21). both: the random rules above the middle and Claude's ideas below, otherwise only the random rules, from the ground up. lit: which ones get a ring. mine: { value, text } of a run that stands among them.
   The dots are as large as they can be without hiding each other, so a window with a new width draws them again. */
const piles_ = new Map();
export function piles(box, list, { both = false, lit = () => false, mine = null }) {
  piles_.set(box, () => piles(box, list, { both, lit, mine })); const { width, height } = box.getBoundingClientRect(), tall = (height || 200) - (mine ? 22 : 0); let size = 9, found; // above the dots is room for the words about the run
  for (;; size -= 1) { found = piled(list, mine ? [mine.value] : [], size / (width || 1000)); if (size === 3 || (found.high.random + (both ? found.high.claude : 0) + 1) * size <= tall) break; }
  const { spots, marks, x, high } = found, step = tall / (height || 200) / (high.random + (both ? high.claude : 0) + 1), middle = 1 - (both ? high.claude + .5 : .25) * step, y = (s) => middle + (s.t.claude ? 1 : -1) * (s.under + .5) * step, dots = (cls, which) => spots.filter((s) => which(s.t)).map((s) => [cls, 'M' + (s.x * 1000).toFixed(1) + ' ' + (y(s) * 1000).toFixed(1) + 'h.01']); // each by itself, because it falls by itself (motion.mjs)
  const zero = make('i', 'upright'), of = (claude) => spots.filter((s) => s.t.claude === claude).map((s) => s.t.usdt), told = (name, all) => all.length ? [count(all.length) + ' ' + name + ' from ' + money(Math.min(...all)) + ' to ' + money(Math.max(...all)) + ' USDT'] : [], run = mine ? [make('i', 'this'), make('span', 'this-word', mine.text)] : []; zero.style.left = pc(x(0)); box.style.setProperty('--dot', size + 'px');
  if (mine) { const at = x(mine.value); run[0].style.left = pc(at); if (at > .5) run[1].style.right = pc(1 - at); else run[1].style.left = pc(at); }
  box.replaceChildren(...marks.map((m) => { const s = make('span', 'under', money(m.value).replace('.00', '')); s.style.left = pc(m.at); return s; }), zero, picture('', [...dots('grey', (t) => !t.claude), ...dots('claude', (t) => t.claude), ...dots('hole', (t) => t.few)]), ...spots.filter((s) => lit(s.t)).map((s) => { const b = make('b', 'me'); b.style.left = pc(s.x); b.style.top = pc(y(s)); return b; }), ...(both ? [make('span', 'whose', 'Random rules'), make('span', 'whose low', 'Claude’s ideas')] : []), ...run);
  box.setAttribute('aria-label', [...(mine ? [mine.text + ' USDT'] : []), ...told('random rules', of(false)), ...told('ideas by Claude', of(true))].join(', and '));
}
addEventListener('resize', () => { for (const again of piles_.values()) again(); });
