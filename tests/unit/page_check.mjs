/* P10.12: runs the scripts that research.html loads, on a stand-in for the browser made from that file: its elements with their nesting and what is hidden at first.
   Run by test_research.py, which gives the answer of /api/research and the job of its verdict. The words and numbers come from tries.mjs (tries_check.mjs); here it is about what reaches the page, and what leaves it.
   There is no layout and no CSS here, so how it looks is for a browser. */
import assert from 'node:assert/strict';
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [folder, tmp] = process.argv.slice(2), text = (...at) => readFileSync(join(...at), 'utf8');
const [told, job] = ['told', 'job'].map((name) => JSON.parse(text(tmp, name + '.json')));

class Part {
  constructor(tag) { Object.assign(this, { tag, up: null, children: [], hidden: false, value: '', className: '', dataset: {}, kept: {}, style: { setProperty(k, v) { this[k] = v; } } }); }
  get textContent() { return this.children.map((c) => typeof c === 'string' ? c : c.textContent).join(''); }
  set textContent(said) { this.replaceChildren(...(said === '' ? [] : [String(said)])); }
  get classList() { return { toggle: (name, on) => { const now = this.className.split(' ').filter((c) => c && c !== name); this.className = [...now, ...(on ? [name] : [])].join(' '); } }; }
  append(...more) { for (const c of more) if (c instanceof Part) c.up = this; this.children.push(...more); }
  replaceChildren(...more) { for (const c of this.children) if (c instanceof Part) c.up = null; this.children = []; this.append(...more); }
  after(part) { part.up = this.up; this.up.children.splice(this.up.children.indexOf(this) + 1, 0, part); }
  setAttribute(k, v) { this.kept[k] = v; }
  getAttribute(k) { return this.kept[k] ?? this[k] ?? null; }
  all() { return [this, ...this.children.flatMap((c) => c instanceof Part ? c.all() : [])]; }
  contains(part) { return this.all().includes(part); }
  querySelector(asked) { return asked.split(' ').reduce((at, one) => at && (at.all().slice(1).find((c) => one[0] === '.' ? c.className.split(' ').includes(one.slice(1)) : c.tag === one) ?? null), this); }
  focus() { document.activeElement = this; }
  getBoundingClientRect() { return { x: 0, y: 0, width: 1000, height: 300 }; }
}
const page = new Part('page'); let at = page;
for (const [, end, tag, more, said] of text(folder, 'research.html').replace(/<!.*?>/gs, '').matchAll(/<(\/?)(\w+)([^>]*)>|([^<]+)/g)) {
  if (said) { at.append(said); continue; }
  if (end) { assert.equal(at.tag, tag, 'research.html closes ' + tag + ' inside ' + at.tag); at = at.up; continue; }
  const part = new Part(tag); at.append(part); if (!['meta', 'link', 'input'].includes(tag)) at = part;
  for (const [, k, v] of more.matchAll(/([\w-]+)(?:="([^"]*)")?/g)) if (k === 'hidden') part.hidden = true; else if (k === 'class') part.className = v; else part.kept[k] = v;
}
/* A name that isn't there is null, as in a browser. What is seen has nothing hidden around it. */
const $ = (id) => page.all().find((part) => part.kept.id === id) ?? null, seen = (id) => { for (let part = $(id); part !== page; part = part.up) if (part.hidden) return false; return true; };
const asked = [], saved = new Map(), heard = {}, wait = setTimeout; let poll = null, answers = {};
Object.assign(globalThis, {
  document: { getElementById: $, querySelector: (one) => page.querySelector(one), createElement: (tag) => new Part(tag), createElementNS: (_, tag) => new Part(tag), activeElement: null },
  location: { now: '#1', get hash() { return this.now; }, set hash(to) { this.now = '#' + to; queueMicrotask(() => heard.hashchange?.()); } }, history: { replaceState() {} }, addEventListener: (name, does) => { heard[name] = does; }, CSS: { escape: String },
  localStorage: { getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, String(v)) },
  setTimeout: (next) => { poll = next; },
  fetch: async (url, sent) => { asked.push([url, sent]); const answer = structuredClone(answers[url]); if (!answer) throw new Error('no answer'); return { json: async () => answer }; },
});
/* The page has done all it can when it waits for the next ten seconds. How long that takes is up to the PC, so the clock here only ends a page that never gets there. */
const settled = async () => { for (const end = Date.now() + 30000; !poll && Date.now() < end;) await new Promise((r) => wait(r, 5)); assert.ok(poll, 'the page doesn’t ask again'); await new Promise((r) => wait(r, 5)); };
const again = async (now) => { answers = now; const next = poll; poll = null; next(); await settled(); };
const said = (id) => $(id).textContent, cells = (row) => row.children.map((c) => c.textContent);

/* The verdict fell 25% early, and 15% in the fall that cost more USDT; the first run is from before P9.6 */
const [judged, first] = [3, 1].map((n) => told.runs.find((r) => r.number === n)), { survival } = judged.honest;
Object.assign(judged.honest, { fall_share: 0.15, worst_fall_share: 0.25 }); delete first.honest.worst_fall_share; delete first.honest.survival;
const all = { '/api/backup': { folder: '', logs: [], problems: [] }, '/api/research': told, ...Object.fromEntries(told.runs.map((r) => ['/api/jobs/' + r.number, r.number === job.number ? job : { steps: [] }])) };
saved.set('valain-loss', '20'); answers = all;
/* The scripts of the page itself, only with addresses that node can load */
mkdirSync(join(tmp, 'static')); writeFileSync(join(tmp, 'static', 'package.json'), '{"type":"module"}');
for (const name of readdirSync(folder)) if (/\.m?js$/.test(name)) writeFileSync(join(tmp, 'static', name), text(folder, name).replaceAll("'/static/", "'./"));
for (const part of page.all()) if (part.tag === 'script') assert.equal(part.kept.type, 'module'); // a browser can't load them otherwise
for (const part of page.all()) if (part.tag === 'script') import(pathToFileURL(join(tmp, part.kept.src))).catch((e) => { console.error(e); process.exit(1); }); // research.js goes on asking, so it never ends
await settled(); assert.equal(said('problem'), '');
assert.deepEqual(['idea', 'choose', 'title', 'table', 'luck', 'could', 'fall', 'bar', 'starts', 'fresh', 'limit', 'none', 'norun'].filter((id) => !seen(id)), ['none', 'norun']);

const slider = (id) => [$(id).tag, $(id).kept.type, $(id).kept.step];
assert.deepEqual([$('which').tag, slider('loss')], ['select', ['input', 'range', '1']]);
/* The table has the largest fall in percent, and never the other one instead */
assert.deepEqual($('runs').children.map((row) => [Number.parseInt(cells(row)[0], 10), cells(row)[3]]), [[3, '25.00%'], [2, '–'], [1, 'not known']]);
assert.equal(said('compared').startsWith('The best white dot reached '), true);

/* The answer, the bar and the sentence below it, at every place of the slider. Nothing of it leaves the browser. */
assert.deepEqual([$('loss').kept.min, $('loss').kept.max].map(Number), [survival.limits[0].limit, survival.limits.at(-1).limit]);
const before = asked.length, move = (id, value) => { $(id).value = String(value); $(id).oninput(); };
assert.equal(said('could'), `No. Over all ${survival.tested} tested days it hit your limit`);
for (const { limit, hit, quickest } of survival.limits) {
  move('loss', limit);
  assert.deepEqual([said('share'), said('could').split('.')[0], $('fall').children[0].className], [limit + '%', limit <= 25 ? 'No' : 'Yes', limit <= 25 ? 'over' : '']);
  assert.deepEqual(said('starts').replace('none', '0').match(/\d+/g).map(Number), [survival.starts, hit, limit, survival.watched, ...(hit ? [quickest] : [])]);
}
move('loss', 30); move('budget', 5432);
assert.equal(said('worst'), 'At its worst, 5,432 USDT would have lost 1,358 USDT. Your limit is 1,629 USDT.');
assert.deepEqual([seen('fall'), seen('fresh'), $('fall').children[0].style.width, $('fall').children[1].style.left], [true, true, '62.50%', '75.00%']);
await new Promise((r) => wait(r, 50)); assert.equal(asked.length, before); assert.deepEqual([...saved], [['valain-loss', '30'], ['valain-budget', '5432']]);
await again(all); assert.ok(asked.length > before);
assert.ok(asked.every(([url, sent]) => sent === undefined && /^\/api\/(backup|research|jobs\/\d+)$/.test(url)), JSON.stringify(asked)); // only questions, and none about the human

/* If the newest result has no such number, there is no answer, no bar and no sentence */
const older = structuredClone(told); for (const r of older.runs) if (r.honest) { delete r.honest.worst_fall_share; delete r.honest.survival; }
await again({ ...all, '/api/research': older });
assert.deepEqual([said('could'), said('starts'), seen('fall'), seen('bar'), seen('fresh')], ['Not known', '', false, false, false]);
/* Another idea is chosen: here the runs without one. Nothing of the idea before stays. */
$('which').onchange({ target: { value: 'none' } }); await new Promise((r) => wait(r, 50));
assert.deepEqual([said('title'), $('runs').children.map((row) => Number.parseInt(cells(row)[0], 10)), seen('limit'), seen('luck')], ['Runs without an idea', [4], false, false]);
console.log('OK');
