/* A stand-in for the browser (P10.12, P10.18), made from an HTML file of the app: its elements with their nesting and what is hidden at first. There is no layout and no CSS here, so how a page looks is for a browser. */
import assert from 'node:assert/strict';
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

/* A canvas that writes down what is painted, since it was last cleared: [what, colour, width, places], and a text as ['text', colour, words, place], its edge as ['edge', colour, words]. painted: how often it was cleared. */
export function brush(wide = 10) {
  let path = []; const did = [], set = { painted: 0, did }, paint = (what) => did.push([what, set[what === 'fill' ? 'fillStyle' : 'strokeStyle'], what === 'fill' ? null : set.lineWidth, path]);
  const does = { clearRect: () => { set.painted += 1; did.length = 0; }, beginPath: () => { path = []; }, moveTo: (x, y) => path.push([x, y]), lineTo: (x, y) => path.push([x, y]), arc: (x, y, r) => path.push([x, y, r]), fill: () => paint('fill'), stroke: () => paint('stroke'), fillText: (text, x, y) => did.push(['text', set.fillStyle, text, [x, y]]), strokeText: (text) => did.push(['edge', set.strokeStyle, text, []]), measureText: () => ({ width: wide }) };
  return new Proxy(set, { get: (o, k) => k in o ? o[k] : does[k] ?? (() => {}), set: (o, k, v) => { o[k] = v; return true; } });
}

/* One step of a selector: .class, #id, [name], [name=value] or a tag */
const fits = (part, one) => one[0] === '.' ? part.className.split(' ').includes(one.slice(1)) : one[0] === '#' ? part.kept.id === one.slice(1) : one[0] !== '[' ? part.tag === one : one.includes('=') ? part.kept[one.slice(1, one.indexOf('='))] === one.slice(one.indexOf('=') + 1, -1) : one.slice(1, -1) in part.kept;

export class Part {
  constructor(tag) { Object.assign(this, { tag, up: null, children: [], hidden: false, disabled: false, value: '', className: '', dataset: {}, kept: {}, style: { setProperty(k, v) { this[k] = v; } } }); }
  get textContent() { return this.children.map((c) => typeof c === 'string' ? c : c.textContent).join(''); }
  set textContent(said) { this.replaceChildren(...(said === '' ? [] : [String(said)])); }
  get id() { return this.kept.id ?? ''; }
  get childElementCount() { return this.children.filter((c) => c instanceof Part).length; }
  get firstChild() { return this.children[0] ?? null; }
  get classList() { return { toggle: (name, on) => { const now = this.className.split(' ').filter((c) => c && c !== name); this.className = [...now, ...(on ? [name] : [])].join(' '); } }; }
  append(...more) { for (const c of more) if (c instanceof Part) c.up = this; this.children.push(...more); }
  replaceChildren(...more) { for (const c of this.children) if (c instanceof Part) c.up = null; this.children = []; this.append(...more); }
  after(part) { part.up = this.up; this.up.children.splice(this.up.children.indexOf(this) + 1, 0, part); }
  setAttribute(k, v) { this.kept[k] = v; }
  getAttribute(k) { return this.kept[k] ?? this[k] ?? null; }
  all(found = []) { found.push(this); for (const c of this.children) if (c instanceof Part) c.all(found); return found; } // one list for all levels: a page is searched thousands of times
  contains(part) { return this.all().includes(part); }
  querySelectorAll(asked) { return asked.split(' ').reduce((at, one) => [...new Set(at.flatMap((p) => p.all().slice(1).filter((c) => fits(c, one))))], [this]); }
  querySelector(asked) { return this.querySelectorAll(asked)[0] ?? null; }
  addEventListener() {}
  /* As in a browser: what is hidden, switched off or takes no focus leaves it where it is */
  focus() { for (let part = this; part; part = part.up) if (part.hidden) return; if (!this.disabled && (['button', 'input', 'select', 'summary', 'textarea'].includes(this.tag) || (this.tag === 'a' && this.getAttribute('href')) || this.getAttribute('tabindex') !== null)) document.activeElement = this; }
  scrollIntoView() {}
  getContext() { return this.g ??= brush(); }
  setPointerCapture() {}
  getBoundingClientRect() { return { x: 0, y: 0, width: 1000, height: 300 }; }
}

/* The page of this file, with its own scripts. answers: what the app says to each address, given again with every call of again(). strict: an address that stays the same says nothing, as in a browser; older checks use it to open a page anew. */
export function browser(folder, file, tmp, hash) {
  const text = (name) => readFileSync(join(folder, name), 'utf8'), page = new Part('page'); let at = page;
  for (const [, end, tag, more, said] of text(file).replace(/<!.*?>/gs, '').matchAll(/<(\/?)(\w+)([^>]*)>|([^<]+)/g)) {
    if (said) { at.append(said); continue; }
    if (end) { assert.equal(at.tag, tag, file + ' closes ' + tag + ' inside ' + at.tag); at = at.up; continue; }
    const part = new Part(tag); at.append(part); if (!['meta', 'link', 'input'].includes(tag) && !more.endsWith('/')) at = part;
    for (const [, k, v] of more.matchAll(/([\w-]+)(?:="([^"]*)")?/g)) if (k === 'hidden') part.hidden = true; else if (k === 'class') part.className = v; else { if (k === 'value') part.value = v; part.kept[k] = v; if (k.startsWith('data-')) part.dataset[k.slice(5)] = v; }
  }
  const names = page.all().map((part) => part.kept.id).filter(Boolean); assert.equal(new Set(names).size, names.length, file + ' has a name twice');
  /* A name that isn't there is null, as in a browser. What is seen has nothing hidden around it. */
  const $ = (id) => page.all().find((part) => part.kept.id === id) ?? null, seen = (id) => { for (let part = $(id); part !== page; part = part.up) if (part.hidden) return false; return true; };
  const hears = (name, does) => { const first = heard[name]; heard[name] = first ? (...e) => { first(...e); does(...e); } : does; };
  const asked = [], saved = new Map(), session = new Map(), sockets = [], heard = {}, state = { answers: {}, poll: null, ticks: [] };
  Object.assign(globalThis, {
    document: { getElementById: $, querySelector: (one) => page.querySelector(one), querySelectorAll: (one) => page.querySelectorAll(one), body: page.querySelector('body'), hidden: false, addEventListener: hears, createElement: (tag) => new Part(tag), createElementNS: (_, tag) => new Part(tag), activeElement: null },
    location: { now: hash, get hash() { return this.now; }, set hash(to) { const was = this.now; this.now = '#' + String(to).replace('#', ''); if (this.now !== was || !state.strict) queueMicrotask(() => heard.hashchange?.()); } }, history: { replaceState(_, __, to) { location.now = to; } }, addEventListener: hears, CSS: { escape: String },
    matchMedia: () => ({ matches: true }), // no motion, so a view changes at once
    localStorage: { getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, String(v)) },
    sessionStorage: { getItem: (k) => session.get(k) ?? null, setItem: (k, v) => session.set(k, String(v)), removeItem: (k) => session.delete(k) },
    WebSocket: class { constructor(url) { this.url = url; sockets.push(this); } close() { this.closed = true; } }, // it stays silent until a check says something to it
    setTimeout: (next) => { state.poll = next; }, setInterval: (does) => { state.ticks.push(does); return does; }, clearInterval: (does) => { state.ticks = state.ticks.filter((t) => t !== does); },
    fetch: async (url, sent) => { asked.push([url, sent]); const answer = structuredClone(state.answers[url]); if (!answer) throw new Error('no answer'); return { json: async () => answer }; },
  });
  /* The scripts of the page itself, only with addresses that node can load */
  const start = () => {
    mkdirSync(join(tmp, 'static'), { recursive: true }); writeFileSync(join(tmp, 'static', 'package.json'), '{"type":"module"}');
    for (const name of readdirSync(folder)) if (/\.m?js$/.test(name)) writeFileSync(join(tmp, 'static', name), text(name).replaceAll("'/static/", "'./"));
    const scripts = page.all().filter((part) => part.tag === 'script'); assert.ok(scripts.length && scripts.every((part) => part.kept.type === 'module')); // a browser can't load them otherwise
    for (const part of scripts) import(pathToFileURL(join(tmp, part.kept.src))).catch((e) => { console.error(e); process.exit(1); }); // a page goes on asking, so it never ends
  };
  return { page, $, seen, asked, saved, session, sockets, heard, state, start, said: (id) => $(id).textContent };
}
