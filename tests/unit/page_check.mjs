/* P10.12, P10.13: runs the scripts that research.html loads, on a stand-in for the browser made from that file: its elements with their nesting and what is hidden at first.
   Run by test_research.py, which gives the answer of /api/research and the job of its verdict. The words and numbers come from tries.mjs (tries_check.mjs); here it is about what reaches the page, and what leaves it.
   There is no layout and no CSS here, so how it looks is for a browser. */
import assert from 'node:assert/strict';
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [folder, tmp] = process.argv.slice(2), text = (...at) => readFileSync(join(...at), 'utf8');
const { count, money, values } = await import(pathToFileURL(join(folder, 'runs.mjs'))), { ratio } = await import(pathToFileURL(join(folder, 'tries.mjs')));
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
/* At first the verdict is still running, and its steps can't be had */
const running = { ...all, '/api/research': { ...told, runs: told.runs.map((r) => r === judged ? { ...r, state: 'running' } : r) } };
saved.set('valain-loss', '20'); answers = { ...running, '/api/jobs/3': undefined };
/* The scripts of the page itself, only with addresses that node can load */
mkdirSync(join(tmp, 'static')); writeFileSync(join(tmp, 'static', 'package.json'), '{"type":"module"}');
for (const name of readdirSync(folder)) if (/\.m?js$/.test(name)) writeFileSync(join(tmp, 'static', name), text(folder, name).replaceAll("'/static/", "'./"));
for (const part of page.all()) if (part.tag === 'script') assert.equal(part.kept.type, 'module'); // a browser can't load them otherwise
for (const part of page.all()) if (part.tag === 'script') import(pathToFileURL(join(tmp, part.kept.src))).catch((e) => { console.error(e); process.exit(1); }); // research.js goes on asking, so it never ends
await settled(); assert.equal(said('problem'), '');

/* The settings map. A lost answer is named and asked for again. */
const slide = (i) => { $('one-try').value = String(i); $('one-try').oninput(); /* text, as in a browser */ }, marks = () => $('places').children.filter((m) => m.tag === 'b'), option = (id) => $(id).children.filter((o) => o.selected).map((o) => o.value);
const shown = () => [said('its-values'), ...$('its-numbers').children.map((row) => row.children[1].textContent)], figures = (s) => [values(s.params), ratio(s.sharpe), count(s.trades), money(s.profit)];
assert.deepEqual([seen('lost'), seen('mapped'), seen('one'), said('map-name'), said('lost').startsWith('The settings of run 3 can’t be shown: ')], [true, false, false, 'Settings map', true]);
/* While the verdict goes on, the view and the try that a human looks at stay */
await again({ ...running, '/api/jobs/3': { ...job, steps: job.steps.slice(0, job.steps.findLastIndex((s) => s.event === 'train')) } });
assert.deepEqual([seen('places'), seen('one'), said('lost'), said('map-name'), option('view')], [true, true, '', 'Settings map of run 3', ['1']]);
slide(2); const kept = shown(); await again(all); assert.deepEqual([option('view'), shown(), $('one-try').value], [['1'], kept, 2]);
/* Each view has every try of its part of the verdict once, at the place of its values, with the numbers of its saved step. The rules have n from 2 to 40 and k from -1.5 to 3. */
const views = {}; let part = null; for (const s of job.steps) if (s.event === 'train' || s.event === 'configurations') views[s.window ?? null] = part = []; else if (s.event === 'try') part.push(s);
assert.deepEqual($('view').children.map((o) => o.value), ['null', '1', '2']); assert.ok(seen('view') && !seen('across') && !seen('up'));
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
const axes = () => [option('across')[0], option('up')[0]]; assert.deepEqual([said('map-name'), axes(), seen('across'), seen('up')], ['Settings map of run 5', ['a', 'b'], true, true]);
assert.deepEqual(marks().map((m) => [m.style.left, m.style.top]), [['calc(0.00% + -5px)', '100.00%'], ['calc(0.00% + 5px)', '100.00%'], ['calc(100.00% + 0px)', '0.00%']]);
for (const [x, at] of [[-5, 1], [5, 2], [999, 3]]) { $('places').onpointerdown({ clientX: x, clientY: at === 3 ? 0 : 300 }); assert.equal($('one-try').value, at); }
const looked = shown(); $('across').onchange({ target: { value: 'b' } }); assert.deepEqual([axes(), shown()], [['b', 'a'], looked]);
$('up').onchange({ target: { value: 'c' } }); assert.deepEqual([axes(), shown()], [['b', 'c'], looked]);
assert.ok(seen('gone') && said('gone').startsWith('Run 9 isn’t shown'));
await again(all);

assert.deepEqual(['idea', 'choose', 'title', 'table', 'luck', 'could', 'fall', 'bar', 'starts', 'fresh', 'limit', 'none', 'norun'].filter((id) => !seen(id)), ['none', 'norun']);
const slider = (id) => [$(id).tag, $(id).kept.type, $(id).kept.step];
assert.deepEqual([...['which', 'view', 'across', 'up'].map((id) => $(id).tag), slider('loss'), slider('one-try')], ['select', 'select', 'select', 'select', ['input', 'range', '1'], ['input', 'range', '1']]);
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

/* The ceiling for all tries (P10.16): it goes to the app under the name `all`, and an answer of the app is what the page shows. What is being typed isn't lost when the page asks again. */
const press = (id) => $(id).onsubmit({ preventDefault() {} }), sent = () => asked.filter(([url]) => url === '/api/limit').map(([, s]) => JSON.parse(s.body)), tries = told.tries.toLocaleString('en-US');
assert.deepEqual([seen('ceiling'), $('most-all').value, said('left-all')], [true, '', 'No ceiling. ' + tries + ' tries on real data so far.']);
press('ceiling-form'); assert.deepEqual([said('refused-all'), sent()], ['Write a number, or press “No ceiling”.', []]);
move('most-all', 8300); await again({ ...all, '/api/research': { ...told, gone: [9] } }); assert.equal($('most-all').value, '8300');
await again(all); answers['/api/limit'] = { idea: 'all', most: 8300 }; await press('ceiling-form'); await new Promise((r) => wait(r, 50));
assert.deepEqual([sent(), said('refused-all'), said('left-all')], [[{ idea: 'all', most: 8300 }], '', '0 tries used, 8,300 left.']);
answers['/api/limit'] = { error: 'Not changed: x' }; $('free-all').onclick(); await new Promise((r) => wait(r, 50));
assert.deepEqual([sent().at(-1), said('refused-all'), said('refused'), said('left-all')], [{ idea: 'all', most: null }, 'Not changed: x', '', '0 tries used, 8,300 left.']);

/* Both forms, each with its own text: the limit of the idea goes out with the number of the idea, and saving one form leaves what is being typed in the other. */
move('most', 70); move('most-all', 9000); await again(all); assert.deepEqual([$('most').value, $('most-all').value], ['70', '9000']);
answers['/api/limit'] = { idea: 1, most: 70 }; await press('limit-form'); await new Promise((r) => wait(r, 50)); assert.deepEqual([sent().at(-1), $('most-all').value], [{ idea: 1, most: 70 }, '9000']);
move('most', 80); answers['/api/limit'] = { idea: 'all', most: 9000 }; await press('ceiling-form'); await new Promise((r) => wait(r, 50)); assert.deepEqual([sent().at(-1), $('most').value], [{ idea: 'all', most: 9000 }, '80']);
await again({ ...all, '/api/research': { ...told, most: 5 } }); assert.deepEqual([$('most').value, String($('most-all').value)], ['80', '5']); // the saved ceiling isn't typed text any more
answers['/api/limit'] = { idea: 1, most: null }; $('free').onclick(); await new Promise((r) => wait(r, 50)); assert.deepEqual(sent().at(-1), { idea: 1, most: null }); await again(all);

/* If the newest result has no such number, there is no answer, no bar and no sentence */
const older = structuredClone(told); for (const r of older.runs) if (r.honest) { delete r.honest.worst_fall_share; delete r.honest.survival; }
await again({ ...all, '/api/research': older });
assert.deepEqual([said('could'), said('starts'), seen('fall'), seen('bar'), seen('fresh')], ['Not known', '', false, false, false]);
/* Another idea is chosen: here the runs without one. Nothing of the idea before stays. */
$('which').onchange({ target: { value: 'none' } }); await new Promise((r) => wait(r, 50));
assert.deepEqual([said('title'), $('runs').children.map((row) => Number.parseInt(cells(row)[0], 10)), seen('limit'), seen('luck')], ['Runs without an idea', [4], false, false]);
/* No runs at all: a sentence, and no map of a run that was shown before */
location.hash = '1'; await again({ ...all, '/api/research': { ...told, runs: [] } });
assert.deepEqual([seen('table'), seen('norun'), said('norun').startsWith('There is no practice run to show, but the record keeps '), seen('luck'), seen('map')], [false, true, true, false, false]);
/* Nothing but a file that can't be read: it is named, instead of "No ideas and no runs yet" */
await again({ ...all, '/api/research': { ideas: [], tries: 0, runs: [], gone: [1] } });
assert.deepEqual([seen('none'), said('norun'), seen('gone'), said('gone')], [false, 'No run to show.', true, 'Run 1 isn’t shown: its file is gone or can’t be read. It may belong here.']);
await again({ ...all, '/api/research': { ideas: [], tries: 0, runs: [], gone: [] } }); assert.deepEqual([seen('none'), seen('idea'), seen('ceiling'), said('problem')], [true, false, true, '']);
/* An app that wasn't restarted after an update sends nothing about lost files */
const { gone, ...before13 } = told; await again({ ...all, '/api/research': before13 }); assert.deepEqual([said('problem'), seen('table'), said('gone')], ['', true, '']);
console.log('OK');
