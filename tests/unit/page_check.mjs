/* P10.12: runs research.js itself, on a stand-in for the page that has only what the script uses. Run by test_research.py, which gives the
   answer of /api/research and the job of its verdict. The words and numbers come from tries.mjs (tries_check.mjs); here it is about what reaches the page, and what leaves it. */
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [folder, tmp] = process.argv.slice(2), read = (name) => readFileSync(join(folder, name), 'utf8');
const [told, job] = ['told', 'job'].map((name) => JSON.parse(readFileSync(join(tmp, name + '.json'), 'utf8')));

class Part {
  constructor(tag) { Object.assign(this, { tag, children: [], hidden: false, value: '', className: '', dataset: {}, kept: {}, style: { setProperty(k, v) { this[k] = v; } } }); }
  get textContent() { return this.children.map((c) => typeof c === 'string' ? c : c.textContent).join(''); }
  set textContent(text) { this.children = text === '' ? [] : [String(text)]; }
  get classList() { return { toggle: (name, on) => { const now = this.className.split(' ').filter((c) => c && c !== name); this.className = [...now, ...(on ? [name] : [])].join(' '); } }; }
  append(...more) { this.children.push(...more); }
  replaceChildren(...more) { this.children = more; }
  setAttribute(k, v) { this.kept[k] = v; }
  getAttribute(k) { return this.kept[k] ?? this[k] ?? null; }
  contains(part) { return this === part || this.children.some((c) => c instanceof Part && c.contains(part)); }
  querySelector() { return null; }
  focus() { document.activeElement = this; }
  getBoundingClientRect() { return { x: 0, y: 0, width: 1000, height: 300 }; }
}
/* Only what research.html has: a name that isn't there is null, as in a browser */
const parts = new Map([...read('research.html').matchAll(/ id="([\w-]+)"/g)].map(([, id]) => [id, new Part('div')])), $ = (id) => parts.get(id);
$('fall').append(new Part('i'), new Part('b'));
const asked = [], saved = new Map(); let poll = null, answers = {};
Object.assign(globalThis, {
  document: { getElementById: (id) => parts.get(id) ?? null, createElement: (tag) => new Part(tag), createElementNS: (_, tag) => new Part(tag), activeElement: null },
  location: { hash: '#1' }, history: { replaceState() {} }, addEventListener() {}, CSS: { escape: String },
  localStorage: { getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, String(v)) },
  setTimeout: (next) => { poll = next; },
  fetch: async (url, sent) => { asked.push([url, sent]); const answer = structuredClone(answers[url]); if (!answer) throw new Error('no answer'); return { json: async () => answer }; },
});
const settled = async () => { for (let i = 0; i < 200; i += 1) await new Promise((r) => setImmediate(r)); };
/* The page asks every ten seconds; here it asks again when told to */
const again = async (now) => { answers = now; const next = poll; poll = null; next?.(); await settled(); assert.ok(poll, 'the page has stopped asking'); };
const said = (id) => $(id).textContent, cells = (row) => row.children.map((c) => c.textContent);

/* The verdict fell 25% early, and 15% in the fall that cost more USDT; the first run is from before P9.6 */
const [judged, first] = [3, 1].map((n) => told.runs.find((r) => r.number === n)), { survival } = judged.honest;
Object.assign(judged.honest, { fall_share: 0.15, worst_fall_share: 0.25 }); delete first.honest.worst_fall_share; delete first.honest.survival;
const all = { '/api/research': told, ...Object.fromEntries(told.runs.map((r) => ['/api/jobs/' + r.number, r.number === job.number ? job : { steps: [] }])) };
saved.set('valain-loss', '20'); answers = all;
const page = join(tmp, 'research.mjs');
writeFileSync(page, read('research.js').replace("'/static/backup.js'", "'data:text/javascript,export const look = () => {};'").replace(/'\/static\/([\w.]+)'/g, (_, name) => JSON.stringify(pathToFileURL(join(folder, name)).href)));
import(pathToFileURL(page)).catch((e) => { console.error(e); process.exitCode = 1; }); // it goes on asking, so it never ends
await settled(); assert.equal(said('problem'), '');

/* The table has the largest fall in percent, and never the other one instead */
assert.deepEqual($('runs').children.map((row) => [Number.parseInt(cells(row)[0], 10), cells(row)[3]]), [[3, '25.00%'], [2, '–'], [1, 'not known']]);
assert.equal(said('compared').startsWith('The best white dot reached '), true);

/* The answer, the bar and the sentence below it, at every place of the slider. Nothing of it leaves the browser. */
const before = asked.length, move = (id, value) => { $(id).value = String(value); $(id).oninput(); };
assert.equal(said('could'), `No. Over all ${survival.tested} tested days it hit your limit`);
for (const { limit, hit, quickest } of survival.limits) {
  move('loss', limit);
  assert.deepEqual([said('share'), said('could').split('.')[0], $('fall').children[0].className], [limit + '%', limit <= 25 ? 'No' : 'Yes', limit <= 25 ? 'over' : '']);
  assert.deepEqual(said('starts').replace('none', '0').match(/\d+/g).map(Number), [survival.starts, hit, limit, survival.watched, ...(hit ? [quickest] : [])]);
}
move('loss', 30); move('budget', 5432);
assert.equal(said('worst'), 'At its worst, 5,432 USDT would have lost 1,358 USDT. Your limit is 1,629 USDT.');
assert.deepEqual([$('fall').hidden, $('fresh').hidden, $('fall').children[0].style.width, $('fall').children[1].style.left], [false, false, '62.50%', '75.00%']);
await settled(); assert.equal(asked.length, before); assert.deepEqual([...saved], [['valain-loss', '30'], ['valain-budget', '5432']]);
await again(all); assert.ok(asked.length > before);
assert.ok(asked.every(([url, sent]) => sent === undefined && /^\/api\/(research|jobs\/\d+)$/.test(url)), JSON.stringify(asked)); // only questions, and none about the human

/* If the newest result has no such number, there is no answer, no bar and no sentence */
const older = structuredClone(told); for (const r of older.runs) if (r.honest) { delete r.honest.worst_fall_share; delete r.honest.survival; }
await again({ ...all, '/api/research': older });
assert.deepEqual([said('could'), said('starts'), $('fall').hidden, $('bar').hidden, $('fresh').hidden], ['Not known', '', true, true, true]);
console.log('OK');
