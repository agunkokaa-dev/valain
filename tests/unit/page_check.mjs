/* P10.12, P10.13: runs research.js itself, on a stand-in for the page that has only what the script uses. Run by test_research.py, which gives the
   answer of /api/research and the job of its verdict. The words and numbers come from tries.mjs (tries_check.mjs); here it is about what reaches the page, and what leaves it. */
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [folder, tmp] = process.argv.slice(2), read = (name) => readFileSync(join(folder, name), 'utf8');
const { count, money, values } = await import(pathToFileURL(join(folder, 'runs.mjs'))), { ratio } = await import(pathToFileURL(join(folder, 'tries.mjs')));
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
/* At first the verdict is still running, and its steps can't be had */
const running = { ...all, '/api/research': { ...told, runs: told.runs.map((r) => r === judged ? { ...r, state: 'running' } : r) } };
saved.set('valain-loss', '20'); answers = { ...running, '/api/jobs/3': undefined };
const page = join(tmp, 'research.mjs');
writeFileSync(page, read('research.js').replace("'/static/backup.js'", "'data:text/javascript,export const look = () => {};'").replace(/'\/static\/([\w.]+)'/g, (_, name) => JSON.stringify(pathToFileURL(join(folder, name)).href)));
import(pathToFileURL(page)).catch((e) => { console.error(e); process.exitCode = 1; }); // it goes on asking, so it never ends
await settled(); assert.equal(said('problem'), '');

/* The settings map. A lost answer is named and asked for again. */
const slide = (i) => { $('one-try').value = i; $('one-try').oninput(); }, marks = () => $('places').children.filter((m) => m.tag === 'b'), option = (id) => $(id).children.filter((o) => o.selected).map((o) => o.value);
const shown = () => [said('its-values'), ...$('its-numbers').children.map((row) => row.children[1].textContent)], figures = (s) => [values(s.params), ratio(s.sharpe), count(s.trades), money(s.profit)];
assert.deepEqual([$('map').hidden, $('mapped').hidden, said('map-name'), said('lost').startsWith('The settings of run 3 can’t be shown: ')], [false, true, 'Settings map', true]);
/* While the verdict goes on, the view and the try that a human looks at stay */
await again({ ...running, '/api/jobs/3': { ...job, steps: job.steps.slice(0, job.steps.findLastIndex((s) => s.event === 'train')) } });
assert.deepEqual([$('mapped').hidden, said('lost'), said('map-name'), option('view')], [false, '', 'Settings map of run 3', ['1']]);
slide(2); const kept = shown(); await again(all); assert.deepEqual([option('view'), shown(), $('one-try').value], [['1'], kept, 2]);
/* Each view has every try of its part of the verdict once, at the place of its values, with the numbers of its saved step. The rules have n from 2 to 40 and k from -1.5 to 3. */
const views = {}; let part = null; for (const s of job.steps) if (s.event === 'train' || s.event === 'configurations') views[s.window ?? null] = part = []; else if (s.event === 'try') part.push(s);
assert.deepEqual($('view').children.map((o) => o.value), ['null', '1', '2']); assert.ok($('for-across').hidden && $('for-up').hidden);
for (const [value, steps] of Object.entries(views)) {
  $('view').onchange({ target: { value } }); assert.deepEqual([option('view'), $('one-try').max, marks().length], [[value], steps.length, steps.length]);
  const all_ = marks().map((_, i) => {
    slide(i + 1); const text = shown(), s = steps.find((x) => values(x.params) === text[0]), mark = marks()[i], { left, top } = mark.style, x = Number.parseFloat(left.slice(5)), y = Number.parseFloat(top);
    assert.deepEqual([left, top, mark.className], ['calc(' + ((s.params.p_n - 2) / 38 * 100).toFixed(2) + '% + 0px)', ((3 - s.params.p_k) / 4.5 * 100).toFixed(2) + '%', (s.sharpe > 0 ? 'plus' : 'minus') + ' picked']);
    assert.equal(marks().filter((m) => m.className.includes('picked')).length, 1);
    slide(1); $('places').onpointermove({ clientX: x * 10, clientY: y * 3 }); assert.deepEqual(shown(), text); // the mouse takes the nearest one
    return text;
  });
  assert.deepEqual(all_.map(String).sort(), steps.map((s) => String(figures(s))).sort());
}
/* Three values: two are chosen, and one that is taken for the other axis changes places with it. Tries at one place are side by side, and the mouse can take each. */
const three = [[1, 5, 9], [1, 5, 2], [3, 6, 9]].map(([a, b, c], i) => ({ event: 'try', params: { p_a: a, p_b: b, p_c: c }, sharpe: i - 1, trades: i, profit: 10 * i }));
const more = { ...judged, number: 5, source: 'let a = ??(1..3, default 1)\nlet b = ??(5..6, default 5)\nlet c = ??(2..9, default 2)' };
const five = { ...all, '/api/research': { ...told, gone: [9], runs: [more, ...told.runs] } };
await again(five); assert.ok(said('lost').startsWith('The settings of run 5 can’t be shown: ')); // and it is asked for again, though no run is going on
await again({ ...five, '/api/jobs/5': { steps: [{ event: 'train', window: 1, of: 1 }, ...three] } }); assert.equal(said('lost'), '');
assert.equal(said('map-name'), 'Settings map of run 3'); $('picks').children.find((b) => b.textContent === '5').onclick(); await settled(); // a new run doesn't take the place of the chosen one
const axes = () => [option('across')[0], option('up')[0]]; assert.deepEqual([said('map-name'), axes(), $('for-across').hidden, $('for-up').hidden], ['Settings map of run 5', ['a', 'b'], false, false]);
assert.deepEqual(marks().map((m) => [m.style.left, m.style.top]), [['calc(0.00% + -5px)', '100.00%'], ['calc(0.00% + 5px)', '100.00%'], ['calc(100.00% + 0px)', '0.00%']]);
for (const [x, at] of [[-5, 1], [5, 2], [999, 3]]) { $('places').onpointerdown({ clientX: x, clientY: at === 3 ? 0 : 300 }); assert.equal($('one-try').value, at); }
const looked = shown(); $('across').onchange({ target: { value: 'b' } }); assert.deepEqual([axes(), shown()], [['b', 'a'], looked]);
$('up').onchange({ target: { value: 'c' } }); assert.deepEqual([axes(), shown()], [['b', 'c'], looked]);
assert.equal(said('gone').startsWith('Run 9 isn’t shown'), true);
await again(all);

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
/* No runs at all: a sentence, and no map of a run that was shown before */
await again({ ...all, '/api/research': { ...told, runs: [] } });
assert.deepEqual([$('table').hidden, $('norun').hidden, said('norun').startsWith('There is no practice run to show, but the record keeps '), $('map').hidden], [true, false, true, true]);
console.log('OK');
