/* What the pages share (P10.18): their parts, made one by one. Text goes in as text only, never as HTML. */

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
