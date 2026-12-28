/* P10.12, P10.13: runs the scripts that research.html loads, in a stand-in for the browser (browser.mjs).
   Run by test_research.py, which gives the answer of /api/research and the job of its verdict. The words and numbers come from tries.mjs (tries_check.mjs); here it is about what reaches the page, and what leaves it.
   There is no layout and no CSS here, so how it looks is for a browser. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { browser } from './browser.mjs';

const [folder, tmp] = process.argv.slice(2), text = (...at) => readFileSync(join(...at), 'utf8');
const { count, money, values } = await import(pathToFileURL(join(folder, 'runs.mjs'))), { ratio } = await import(pathToFileURL(join(folder, 'tries.mjs')));
const [told, job] = ['told', 'job'].map((name) => JSON.parse(text(tmp, name + '.json')));

const wait = setTimeout, { page, $, seen, asked, saved, heard, state, start, said } = browser(folder, 'research.html', tmp, '#1');
/* The page has done all it can when it waits for the next ten seconds. How long that takes is up to the PC, so the clock here only ends a page that never gets there. */
const settled = async () => { for (const end = Date.now() + 30000; !state.poll && Date.now() < end;) await new Promise((r) => wait(r, 5)); assert.ok(state.poll, 'the page doesn’t ask again'); await new Promise((r) => wait(r, 5)); };
const again = async (now) => { state.answers = now; const next = state.poll; state.poll = null; next(); await settled(); };
const cells = (row) => row.children.map((c) => c.textContent);

/* The verdict fell 25% early, and 15% in the fall that cost more USDT; the first run is from before P9.6 */
const [judged, first] = [3, 1].map((n) => told.runs.find((r) => r.number === n));
Object.assign(judged.honest, { fall_share: 0.15, worst_fall_share: 0.25 }); delete first.honest.worst_fall_share;
const all = { '/api/backup': { folder: '', logs: [], problems: [] }, '/api/research': told, ...Object.fromEntries(told.runs.map((r) => ['/api/jobs/' + r.number, r.number === job.number ? job : { steps: [] }])) };
/* At first the verdict is still running, and its steps can't be had */
const running = { ...all, '/api/research': { ...told, runs: told.runs.map((r) => r === judged ? { ...r, state: 'running' } : r) } };
state.answers = { ...running, '/api/jobs/3': undefined };
start(); await settled(); assert.equal(said('problem'), '');

/* The settings map. A lost answer is named and asked for again. */
const slide = (i) => { $('one-try').value = String(i); $('one-try').oninput(); /* text, as in a browser */ }, marks = () => $('places').children.filter((m) => m.tag === 'b'), option = (id) => $(id).children.filter((o) => o.selected).map((o) => o.value);
const shown = () => [said('its-values'), ...$('its-numbers').children.map((row) => row.children[1].textContent)], figures = (s) => [values(s.params), ratio(s.sharpe), count(s.trades), money(s.profit)];
assert.deepEqual([seen('lost'), seen('mapped'), seen('one'), said('map-name'), said('lost').startsWith('The settings of run 3 can’t be shown: ')], [true, false, false, 'Settings map', true]);
/* While the verdict goes on, the view and the try that a human looks at stay */
await again({ ...running, '/api/jobs/3': { ...job, steps: job.steps.slice(0, job.steps.findLastIndex((s) => s.event === 'train')) } });
assert.deepEqual([seen('space'), seen('one'), said('lost'), said('map-name'), option('view')], [true, true, '', 'Settings map of run 3', ['1']]);
slide(2); const kept = shown(); await again(all); assert.deepEqual([option('view'), shown(), $('one-try').value], [['1'], kept, 2]);
/* It opens in 3D, and says so. The rest of this check is about the flat picture. */
assert.deepEqual([seen('ways'), seen('solid'), seen('level'), $('in-3d').kept['aria-pressed'], $('in-flat').kept['aria-pressed']], [true, true, false, 'true', 'false']); $('in-flat').onclick(); assert.deepEqual([seen('ways'), seen('solid'), seen('level'), $('in-3d').kept['aria-pressed'], option('view')], [true, false, true, 'false', ['1']]);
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
$('in-3d').onclick(); assert.deepEqual([seen('ways'), seen('solid'), seen('level')], [false, false, true]); $('in-flat').onclick(); // three values: several tries would stand in one place at different heights
assert.deepEqual(marks().map((m) => [m.style.left, m.style.top]), [['calc(0.00% + -5px)', '100.00%'], ['calc(0.00% + 5px)', '100.00%'], ['calc(100.00% + 0px)', '0.00%']]);
for (const [x, at] of [[-5, 1], [5, 2], [999, 3]]) { $('places').onpointerdown({ clientX: x, clientY: at === 3 ? 0 : 300 }); assert.equal($('one-try').value, at); }
const looked = shown(); $('across').onchange({ target: { value: 'b' } }); assert.deepEqual([axes(), shown()], [['b', 'a'], looked]);
$('up').onchange({ target: { value: 'c' } }); assert.deepEqual([axes(), shown()], [['b', 'c'], looked]);
assert.ok(seen('gone') && said('gone').startsWith('Run 9 isn’t shown'));
await again(all);

assert.deepEqual(['idea', 'choose', 'title', 'table', 'luck', 'limit', 'none', 'norun'].filter((id) => !seen(id)), ['none', 'norun']);
const slider = (id) => [$(id).tag, $(id).kept.type, $(id).kept.step];
assert.deepEqual([...['which', 'view', 'across', 'up'].map((id) => $(id).tag), slider('one-try')], ['select', 'select', 'select', 'select', ['input', 'range', '1']]);
/* The table has the largest fall in percent, and never the other one instead */
assert.deepEqual($('runs').children.map((row) => [Number.parseInt(cells(row)[0], 10), cells(row)[3]]), [[3, '25.00%'], [2, '–'], [1, 'not known']]);
assert.equal(said('compared').startsWith('The best white dot reached '), true);

/* The accounts over each other (P10.20): the newest three first, at most three, and a search has none. Ticking builds no row anew, so the keyboard stays where it is and an open list stays open. */
{
  const box = (n) => $('runs').children.find((row) => Number.parseInt(cells(row)[0], 10) === n).children[0].children[0], ticks = () => [3, 2, 1].map((n) => [box(n).checked, box(n).disabled]), on = async (n, v) => { box(n).checked = v; box(n).onchange(); await new Promise((r) => wait(r, 20)); };
  const tags = () => $('laid').children.filter((c) => c.className?.startsWith('mark lay')).map((c) => [c.className, c.textContent]), begin = { event: 'begin' }, one = (n, days) => ({ ...job, number: n, kind: 'backtest', days: ['2021-01-01', '2021-01-04'], steps: [begin, { event: 'tested', window: 1, profit: days.reduce((a, b) => a + b, 0), trades: 1, days }, { event: 'end', state: 'done' }] });
  assert.deepEqual([box(3).type, box(3).kept['aria-label'], ticks()], ['checkbox', 'Lay the account of run 3 over the others', [[true, false], [false, true], [true, false]]]);
  const three_ = { ...told, runs: [{ ...first, number: 7 }, { ...first, number: 6 }, { ...first, number: 15 }, ...told.runs] }, now = { ...all, '/api/research': three_, '/api/jobs/7': one(7, [5, -2, 1]), '/api/jobs/6': one(6, [10, 0]), '/api/jobs/15': { error: 'Not there' } };
  await again(now); assert.deepEqual([tags(), said('over-read')], [[['mark lay2', 'Run 6'], ['mark lay1', 'Run 7']], 'The account of run 15 can’t be shown: Not there Move over the picture to read a day.']);
  assert.deepEqual([box(3).checked, box(3).disabled, box(15).checked, box(15).disabled], [false, true, true, false]); // three are ticked, so no fourth
  const row = box(15); await on(15, false); assert.ok(box(15) === row && !box(3).disabled && said('over-read') === 'Move over the picture to read a day.');
  /* Each line begins at 0 and ends where its account ends, on one scale: 0 to 10 USDT, three days */
  const drawn = () => $('laid').all().filter((c) => c.tag === 'path' && /^lay/.test(c.kept.class)).map((c) => c.kept.d.split(/[ML]/).slice(1).map((s) => s.split(' ').map((v) => Math.round(Number(v))))); assert.deepEqual(drawn(), [[[0, 1000], [333, 500], [667, 700], [1000, 600]], [[0, 1000], [333, 0], [667, 0]]]);
  assert.deepEqual($('laid').children.filter((c) => c.className?.startsWith('mark lay')).map((c) => c.style.top), ['0.00%', '60.00%']);
  /* What is read is the sum up to that day: here three days are 1,000 pixels */
  const touch = $('laid-touch'), at = (x) => { touch.onpointermove({ clientX: x }); return said('over-read'); }; assert.deepEqual([at(1), at(400), at(999)], ['1 Jan 2021: run 7 +5.00, run 6 +10.00 USDT.', '2 Jan 2021: run 7 +3.00, run 6 +10.00 USDT.', '3 Jan 2021: run 7 +4.00, run 6 +10.00 at its end USDT.']);
  await again(now); assert.equal(said('over-read').slice(0, 10), '3 Jan 2021'); // asking again wipes nothing away
  touch.onpointerleave(); assert.ok(!seen('laid-cross')); const key = (k) => { let stopped = false; touch.onkeydown({ key: k, preventDefault() { stopped = true; } }); return [stopped, said('over-read').slice(0, 10)]; };
  assert.deepEqual([key('ArrowRight'), key('ArrowRight'), key('ArrowLeft'), key('ArrowLeft'), key('Tab')], [[true, '1 Jan 2021'], [true, '2 Jan 2021'], [true, '1 Jan 2021'], [true, '1 Jan 2021'], [false, '1 Jan 2021']]); touch.onblur();
  await on(7, false); await on(6, false); assert.ok(!seen('over')); await on(6, true); assert.deepEqual([tags(), seen('over')], [[['mark lay1', 'Run 6']], true]); await on(6, false); await again(all);
}
/* Another entry: nothing of the one before stays, also if its answer comes later. A file with a step missing gives no account, instead of a wrong one. What changed is marked in the rules. */
{
  const rules = (...lines) => ['dsl 1', 'strategy other', ...lines].join('\n'), begin = { event: 'begin' }, tested = { event: 'tested', window: 1, profit: 5, trades: 1, days: [2, 3] }, file = (n, ...steps) => ({ ...job, number: n, kind: 'backtest', days: ['2021-01-01', '2021-01-03'], steps: [begin, ...steps, { event: 'end', state: 'done' }] });
  const runs = [{ ...first, number: 32, strategy: 'late', idea: null }, { ...first, number: 31, strategy: 'other', idea: null, source: rules('long when b', 'stoploss 5%') }, { ...first, number: 30, strategy: 'other', idea: null, source: rules('long when a', 'stoploss 5%') }];
  const tags = () => $('laid').children.filter((c) => c.className?.startsWith('mark lay')).map((c) => c.textContent), choose = (value) => $('which').onchange({ target: { value } });
  await again({ ...all, '/api/research': { ...told, runs: [...runs, ...told.runs] }, '/api/jobs/32': file(32, tested), '/api/jobs/31': file(31, tested), '/api/jobs/30': file(30, { ...tested, window: 9 }, tested) });
  choose('other'); await new Promise((r) => wait(r, 50)); assert.deepEqual([tags(), said('over-read')], [['Run 31'], 'Run 30 has no account to show. Move over the picture to read a day.']);
  const [new_, old_] = $('runs').children.map((row) => row.children[0].all().filter((c) => c.className === 'rules').map((c) => c.children.map((l) => l.children.map((w) => [w.tag, w.textContent?.trim()]))));
  assert.deepEqual([new_[0], new_[1].slice(1).length, old_.length], [[[['span', 'long when'], ['del', 'a'], ['ins', 'b']]], 2, 1]); // only what changed, then all in a list that opens; the first version has only that list
  choose('late'); choose('other'); await new Promise((r) => wait(r, 50)); assert.deepEqual([said('title'), tags()], ['other', ['Run 31']]);
  const box = $('runs').children[0].children[0].children[0]; box.checked = false; box.onchange(); await new Promise((r) => wait(r, 20)); assert.deepEqual([tags(), said('laid')], [[], 'Run 30 has no account to show.']);
  choose('late'); await new Promise((r) => wait(r, 50)); choose('other'); await new Promise((r) => wait(r, 50)); assert.deepEqual(tags(), ['Run 31']); // chosen anew, so nothing is ticked by hand any more
  choose('1'); await again(all);
}
/* Twelve runs at first, then more */
{
  const lots = Array.from({ length: 30 }, (_, i) => ({ ...first, number: 40 - i })), long = { ...all, '/api/research': { ...told, runs: [...lots, ...told.runs] } }, size = () => [$('runs').children.length, seen('rest'), said('shown')];
  await again(long); assert.deepEqual(size(), [12, true, '12 of 33 runs']); $('more-runs').onclick(); assert.deepEqual(size(), [24, true, '24 of 33 runs']); $('more-runs').onclick(); assert.deepEqual(size(), [33, false, '33 of 33 runs']); await again(all);
}
/* The neighbours of the chosen try: marked on the map and in the row, and told */
$('view').onchange({ target: { value: '1' } }); slide(1);
{
  const tries = views['1'], near = marks().filter((m) => m.className.includes('near')).length; assert.equal(near, Math.min(6, tries.length - 1)); assert.match(said('around'), /earn/); assert.ok($('one-try').kept['aria-valuetext'].endsWith(said('around')));
  assert.equal($('places').all().find((c) => c.kept.class === 'web').kept.d.split('M').length - 1, near); assert.ok(!$('heap').querySelector('.best') && /fewer days/.test(said('heap-said'))); // the luck line isn't theirs
  $('view').onchange({ target: { value: 'null' } }); assert.ok($('heap').querySelector('.best')); const above = views.null.filter((s) => s.sharpe > judged.luck.sharpe).length; assert.ok(said('heap-said').includes(' ' + above + ' of these ' + views.null.length + ' lie above it.'));
}
/* Window by window: what the steps say was chosen, and what the unseen days brought */
{
  const chose = (k) => job.steps.filter((s) => s.event === 'test').map((s) => String(s.params[k]).replace('-', '−')), got = job.steps.filter((s) => s.event === 'tested').map((s) => money(s.profit)), table = () => $('by').children.map((row) => cells(row).slice(2));
  assert.deepEqual([seen('by-window'), $('value').children.map((o) => o.value), table()], [true, ['n', 'k'], chose('p_n').map((v, i) => [v, got[i]])]);
  const ring = (row) => row.all().find((c) => c.className === 'ring').style.left, violet = (row) => row.all().find((c) => c.kept.class === 'plus').kept.d.split('M').length - 1, param = job.steps.filter((s) => s.event === 'test').map((s) => ((s.params.p_n - 2) / 38 * 100).toFixed(2) + '%');
  assert.deepEqual($('by').children.map((row) => [ring(row), violet(row)]), param.map((v, i) => [v, views[i + 1].filter((s) => s.sharpe > 0).length]));
  $('value').onchange({ target: { value: 'k' } }); assert.deepEqual([table(), said('value-range')], [chose('p_k').map((v, i) => [v, got[i]]), '→ k, from −1.5 to 3']); $('value').onchange({ target: { value: 'n' } });
}
/* 3D and flat say the same words about each try, and a click in 3D chooses the try under it, by the same address in the list */
{
  const words = () => ['which-try', 'its-values', 'its-numbers', 'around', 'its-window', 'about', 'heap-said'].map(said), painted = () => $('canvas').getContext().painted, { SIDE, ABOVE, camera, landscape, ridges } = await import(pathToFileURL(join(folder, 'scene.mjs'))), { laid, rows, settings } = await import(pathToFileURL(join(folder, 'tries.mjs'))), { read: retold } = await import(pathToFileURL(join(folder, 'runs.mjs')));
  const press = (turn) => $('turns').children.find((b) => b.dataset.turn === turn).onclick(), at = (see, t) => { const [a, b] = see(t.at); const e = { clientX: a, clientY: b, button: 0 }; $('space').onpointerdown(e); $('space').onpointerup(e); };
  for (const [value, tries] of Object.entries(views)) {
    const flat_ = []; $('in-flat').onclick(); $('view').onchange({ target: { value } }); for (let i = 1; i <= tries.length; i += 1) { slide(i); flat_.push(words()); }
    $('in-3d').onclick(); assert.deepEqual([seen('solid'), option('view'), words()], [true, [value], flat_.at(-1)]); for (let i = 1; i <= tries.length; i += 1) { const n = painted(); slide(i); assert.deepEqual([words(), painted()], [flat_[i - 1], n + 1]); }
    const { maps } = settings(job.steps), m = maps.find((v) => String(v.window) === value), scene = landscape(laid(m.tries, judged.source, 'n', 'k').dots, value === 'null' ? judged.luck.sharpe : null); assert.equal(/grey sheet/.test(said('solid-said')), value === 'null');
    for (const [turn, view] of [['side', SIDE], ['above', ABOVE]]) { press(turn); const see = camera(view, scene, 1000, 300); scene.tries.forEach((t, i) => { at(see, t); assert.deepEqual([words(), option('view')], [flat_[i], [value]]); }); }
  }
  const step = job.steps.find((s) => s.event === 'test' && s.window === 2), profit = job.steps.find((s) => s.event === 'tested' && s.window === 2).profit; $('view').onchange({ target: { value: '2' } }); assert.deepEqual([said('its-window'), said('its-values')], ['Window 2 chose ' + values(step.params) + '. The unseen days after it brought ' + money(profit) + ' USDT.', values(step.params)]); // it begins at the value that was chosen
  assert.ok(said('solid-said').includes('less than 30% of the ranges apart'));
  /* One tuned value: all windows at once, and it begins with the first one. A click on another ridge goes to that window. The fixed settings have no ridge, so they are flat, and the button leads back. */
  const strip = (s) => s.params ? { ...s, params: { p_n: s.params.p_n } } : s, single = { ...job, steps: job.steps.map(strip) }, alone = { ...judged, number: 8, source: judged.source.replace(/let k.*/, '') }, now = { ...all, '/api/research': { ...told, runs: [alone] }, '/api/jobs/8': single };
  { await again(now); const [a, b] = job.steps.filter((s) => s.event === 'test').map((s) => 'n = ' + s.params.p_n); assert.deepEqual([seen('solid'), option('view'), said('its-values')], [true, ['1'], a]);
    press('side'); const scene = ridges(rows(retold(single, single.steps), settings(single.steps).maps, 'n', alone.source), 'n'); at(camera(SIDE, scene, 1000, 300), scene.chosen[1]); assert.deepEqual([option('view'), said('its-values')], [['2'], b]); const three = words(); $('in-flat').onclick(); assert.deepEqual([seen('level'), words()], [true, three]); $('in-3d').onclick(); assert.deepEqual([seen('solid'), words()], [true, three]);
    $('view').onchange({ target: { value: 'null' } }); assert.deepEqual([seen('ways'), seen('solid'), seen('level'), option('view')], [true, false, true, ['null']]); $('in-3d').onclick(); assert.deepEqual([seen('solid'), option('view'), said('its-values')], [true, ['1'], a]); }
  /* A search with one value has one ridge: nothing to turn. An exam has nothing at all. */
  await again({ ...now, '/api/research': { ...told, runs: [{ ...alone, number: 9, kind: 'hyperopt', luck: null }] }, '/api/jobs/9': { ...single, number: 9, kind: 'hyperopt', days: ['2021-01-01', '2021-01-02'], steps: single.steps.filter((s) => s.event === 'try').slice(0, 2).reduce((l, s) => [...l, s], [{ event: 'begin' }, { event: 'train', window: 1, of: 1, tries: 2, text: '' }]) } }); assert.deepEqual([seen('map'), seen('ways'), seen('solid'), seen('level')], [true, false, false, true]);
  await again(all); $('in-flat').onclick();
}
/* What is about the human only is on the Backtest page since P10.19 (backtest_check.mjs) */
assert.deepEqual(['could', 'budget', 'loss', 'starts'].map((id) => $(id)), [null, null, null, null]);
const before = asked.length, move = (id, value) => { $(id).value = String(value); $(id).oninput(); };
await new Promise((r) => wait(r, 50)); assert.deepEqual([asked.length, ...saved], [before]);
await again(all); assert.ok(asked.length > before);
assert.ok(asked.every(([url, sent]) => sent === undefined && /^\/api\/(backup|research|jobs\/\d+)$/.test(url)), JSON.stringify(asked)); // only questions, and none about the human

/* The ceiling for all tries (P10.16): it goes to the app under the name `all`, and an answer of the app is what the page shows. What is being typed isn't lost when the page asks again. */
const press = (id) => $(id).onsubmit({ preventDefault() {} }), sent = () => asked.filter(([url]) => url === '/api/limit').map(([, s]) => JSON.parse(s.body)), tries = told.tries.toLocaleString('en-US');
assert.deepEqual([seen('ceiling'), $('most-all').value, said('left-all')], [true, '', 'No ceiling. ' + tries + ' tries on real data so far.']);
/* What a run would add. Pressing starts nothing and sends nothing. */
{
  const one = (n) => $('what-if').children.find((b) => b.dataset.tries === n), widths = () => $('room').children.map((c) => [c.style.width, c.className]);
  assert.deepEqual([one('1').textContent, one('100').textContent, one('1343').textContent], ['A backtest', 'A search of 100', 'A verdict']); await again({ ...all, '/api/research': { ...told, tries: 50, most: 200 } }); const then = asked.length;
  one('100').onclick(); assert.deepEqual([said('adds'), widths(), one('100').kept['aria-pressed'], one('1').kept['aria-pressed']], ['A search of 100 adds 100 tries. Then 150 of your 200 would be used.', [['25.00%', ''], ['50.00%', 'more']], 'true', 'false']);
  one('1343').onclick(); assert.deepEqual([said('adds').endsWith('That is past your ceiling, so it would be refused.'), widths()[1]], [true, ['75.00%', 'more over']]); one('1343').onclick(); assert.deepEqual([said('adds'), asked.length], ['Press one. It starts nothing.', then]); await again(all);
}
press('ceiling-form'); assert.deepEqual([said('refused-all'), sent()], ['Write a number, or press “No ceiling”.', []]);
move('most-all', 8300); await again({ ...all, '/api/research': { ...told, gone: [9] } }); assert.equal($('most-all').value, '8300');
await again(all); state.answers['/api/limit'] = { idea: 'all', most: 8300 }; await press('ceiling-form'); await new Promise((r) => wait(r, 50));
assert.deepEqual([sent(), said('refused-all'), said('left-all')], [[{ idea: 'all', most: 8300 }], '', '0 tries used, 8,300 left.']);
state.answers['/api/limit'] = { error: 'Not changed: x' }; $('free-all').onclick(); await new Promise((r) => wait(r, 50));
assert.deepEqual([sent().at(-1), said('refused-all'), said('refused'), said('left-all')], [{ idea: 'all', most: null }, 'Not changed: x', '', '0 tries used, 8,300 left.']);

/* Both forms, each with its own text: the limit of the idea goes out with the number of the idea, and saving one form leaves what is being typed in the other. */
move('most', 70); move('most-all', 9000); await again(all); assert.deepEqual([$('most').value, $('most-all').value], ['70', '9000']);
state.answers['/api/limit'] = { idea: 1, most: 70 }; await press('limit-form'); await new Promise((r) => wait(r, 50)); assert.deepEqual([sent().at(-1), $('most-all').value], [{ idea: 1, most: 70 }, '9000']);
move('most', 80); state.answers['/api/limit'] = { idea: 'all', most: 9000 }; await press('ceiling-form'); await new Promise((r) => wait(r, 50)); assert.deepEqual([sent().at(-1), $('most').value], [{ idea: 'all', most: 9000 }, '80']);
await again({ ...all, '/api/research': { ...told, most: 5 } }); assert.deepEqual([$('most').value, String($('most-all').value)], ['80', '5']); // the saved ceiling isn't typed text any more
state.answers['/api/limit'] = { idea: 1, most: null }; $('free').onclick(); await new Promise((r) => wait(r, 50)); assert.deepEqual(sent().at(-1), { idea: 1, most: null }); await again(all);

/* Another idea is chosen: here the runs without one. Nothing of the idea before stays. */
const entry = told.runs.find((r) => r.number === 4).strategy; assert.deepEqual($('which').children.map((g) => [g.label, g.children.map((o) => [o.value, o.textContent, o.selected])]), [['Ideas', [['1', '1. Buyers wait below', true]]], ['Runs without an idea', [[entry, entry, false]]]]);
$('which').onchange({ target: { value: entry } }); await new Promise((r) => wait(r, 50));
assert.deepEqual([said('title'), $('runs').children.map((row) => Number.parseInt(cells(row)[0], 10)), seen('limit'), seen('luck'), seen('by-window'), location.hash], [entry, [4], false, false, false, '#' + entry]);
/* Against chance (P10.21): the 118 dots, the idea of the strategy that is shown, its three twins, and their accounts if their very runs are on this PC */
{
  const dots = (cls) => $('piles').all().filter((p) => p.kept.class === cls).flatMap((p) => p.kept.d.split('M').slice(1)), bars = () => $('twins').children.map((b) => b.children.slice(0, 2).map((c) => c.textContent)), rest = () => new Promise((r) => wait(r, 30)), tags = () => $('twins-laid').children.filter((c) => c.className?.startsWith('mark ')).map((c) => c.textContent).sort();
  assert.deepEqual([seen('chance'), said('chance-said'), dots('grey').length, dots('claude').length, dots('hole').length], [true, 'Claude’s ideas did not beat chance: 9 of 30 earned, 34 of 90 random rules did, and 18 were needed.', 88, 30, 2]); assert.deepEqual($('piles').kept['aria-label'], '88 random rules from −8,384.37 to +13,694.64 USDT, and 30 ideas by Claude from −4,372.85 to +9,621.85 USDT');
  { const y = (cls) => dots(cls).map((d) => Number.parseFloat(d.split(' ')[1])), [up, down] = [y('grey'), y('claude')]; assert.ok(Math.min(...up) > 0 && Math.max(...up) < Math.min(...down) && Math.max(...down) < 1000); } // random above, Claude below, all inside
  const pick = async (v) => { $('twin').onchange({ target: { value: String(v) } }); await rest(); }, rings = () => $('piles').children.filter((c) => c.className === 'me').length;
  await pick(1); assert.deepEqual([bars(), rings(), seen('twins-over'), said('twins-lost')], [[['1. slow_breakout', '+6,696.98'], ['Random rule 1', '+6,003.77'], ['Random rule 31', '+3,144.42'], ['Random rule 61', '+5,257.03']], 4, false, 'None of these accounts can be shown here: their files aren’t on this PC or can’t be read.']);
  await pick(28); assert.deepEqual([bars().length, rings(), said('twins-lost').split('.')[0]], [3, 3, 'Random rule 88 has no result: it had 10 trades or fewer']);
  /* Runs of the same names, but only the one with the result of the table is the run of the check. The strategy that is shown chooses the idea. */
  const like = (number, strategy, profit, more = {}) => ({ ...first, number, strategy, idea: null, kind: 'backtest', state: 'done', made_up: false, pairs: ['BTCUSDT', 'SOLUSDT', 'SXPUSDT'], days: ['2021-01-01', '2023-12-31'], timeframe: '1h', wallet: 10000, stake_amount: 1000, max_open_trades: 3, costs: first.costs.map((c) => ({ ...c, profit })), ...more });
  const list = [like(75, 'random_62', -842.07, { days: ['2021-01-01', '2022-12-31'] }), like(74, 'random_32', 12), like(73, 'random_02', -1197.93), like(72, 'crowded_side', 5), like(71, 'crowded_side', -1326.42)], saved_ = (r) => ({ ...job, ...r, steps: [{ event: 'tested', window: 1, profit: r.costs[1].profit, trades: 9, days: [r.costs[1].profit - 1, 1, ...new Array(1093).fill(0)] }] }), now = { ...all, '/api/research': { ...told, runs: [...list, ...told.runs] }, ...Object.fromEntries(list.map((r) => ['/api/jobs/' + r.number, saved_(r)])) };
  await again(now); $('which').onchange({ target: { value: 'crowded_side' } }); await rest(); const from = asked.length; await again(now); assert.deepEqual(asked.slice(from).filter(([url]) => url.startsWith('/api/jobs/')), []);
  assert.deepEqual([seen('twins-over'), tags(), said('twins-lost'), $('twins-laid-years').children.map((c) => c.textContent)], [true, ['Idea', 'No. 2'], 'Not all of these accounts can be shown here: their files aren’t on this PC or can’t be read.', ['2021', '2022', '2023']]);
  await pick(1); assert.ok(!seen('twins-over')); $('twin').onchange({ target: { value: '2' } }); await pick(1); assert.ok(!seen('twins-over')); // an answer that comes too late is for another idea $('which').onchange({ target: { value: '1' } }); await rest(); assert.equal($('twin').children.findIndex((o) => o.selected), 0); $('which').onchange({ target: { value: 'crowded_side' } }); await rest(); assert.ok(seen('twins-over')); $('which').onchange({ target: { value: '1' } }); await again(all);
}
/* No runs at all: a sentence, and no map of a run that was shown before */
location.hash = '1'; await again({ ...all, '/api/research': { ...told, runs: [] } });
assert.deepEqual([seen('table'), seen('norun'), said('norun').startsWith('There is no practice run to show, but the record keeps '), seen('luck'), seen('map'), seen('chance')], [false, true, true, false, false, true]);
/* Nothing but a file that can't be read: it is named, instead of "No ideas and no runs yet" */
await again({ ...all, '/api/research': { ideas: [], tries: 0, runs: [], gone: [1] } });
assert.deepEqual([seen('none'), said('norun'), seen('gone'), said('gone')], [false, 'No run to show.', true, 'Run 1 isn’t shown: its file is gone or can’t be read. It may belong here.']);
await again({ ...all, '/api/research': { ideas: [], tries: 0, runs: [], gone: [] } }); assert.deepEqual([seen('none'), seen('idea'), seen('ceiling'), said('problem')], [true, false, true, '']);
/* An app that wasn't restarted after an update sends nothing about lost files */
const { gone, ...before13 } = told; await again({ ...all, '/api/research': before13 }); assert.deepEqual([said('problem'), seen('table'), said('gone')], ['', true, '']);
console.log('OK');
