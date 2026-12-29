/* P10.26: runs the scripts of work.html in a stand-in for the browser (browser.mjs): read the rules, press Run, watch, read the answer.
   Run by test_work.py, which gives the answers of the real app before and after a run on made-up data. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { browser } from './browser.mjs';

const [folder, tmp] = process.argv.slice(2), told = JSON.parse(readFileSync(join(tmp, 'told.json'), 'utf8')), load = (name) => import(pathToFileURL(join(folder, name)));
const { common, first, own, place, stages, tries, twin, wrong } = await load('work.mjs'), { money } = await load('runs.mjs'), wait = setTimeout, rest = (ms = 20) => new Promise((r) => wait(r, ms));

/* ---------- what the page works out ---------- */
assert.deepEqual(['#example-funding_fade', '#run-12', '#idea-3', '#watch-4'].map(place), [{ place: 'example', name: 'funding_fade' }, { place: 'run', name: '12' }, { place: 'idea', name: '3' }, { place: 'watch', name: '4' }]);
for (const odd of ['', '#', '#run-0', '#run-x', '#run-1x', '#watch-1234567890', '#file-a', '#example-..', '#example-a/b']) assert.equal(place(odd), null, odd);
const coin = (pair, from, to, why = '') => ({ pair, first: from, last: to, why }), real = { name: 'r', made_up: false, coins: [coin('AUSDT', '2020-01-01', '2023-12-31'), coin('BUSDT', '2021-01-01', '2023-12-31'), coin('CUSDT', '2022-05-01', '2023-12-31'), coin('DUSDT', '2024-01-10', '2023-12-31', 'no practice days')] };
assert.deepEqual(common(real.coins.slice(0, 3)), ['2022-05-01', '2023-12-31']); assert.deepEqual([common([]), common([coin('A', '2021-01-01', '2021-02-01'), coin('B', '2021-03-01', '2021-04-01')])], [null, null]);
assert.deepEqual(first(real), { pairs: ['AUSDT', 'BUSDT'], days: ['2021-01-01', '2023-12-31'] }); // as in the check of the ideas
assert.deepEqual(first({ ...real, made_up: true }).pairs, ['AUSDT', 'BUSDT', 'CUSDT']); assert.deepEqual([first(null), first({ coins: [] })], [{ pairs: [], days: ['', ''] }, { pairs: [], days: ['', ''] }]);
const good = { ...first(real), stake_amount: 1000, wallet: 10000, max_open_trades: 3 }; assert.equal(wrong(real, good), '');
for (const [more, why] of [[{ pairs: [] }, 'Choose a coin'], [{ days: ['', '2023-12-31'] }, 'first and the last day'], [{ days: ['2022-01-02', '2022-01-01'] }, 'before the first'], [{ days: ['2021-01-01', '2024-01-01'] }, 'practice days from'], [{ stake_amount: NaN }, 'more than 0'], [{ stake_amount: 9950 }, '99%'], [{ max_open_trades: 0 }, 'whole number'], [{ max_open_trades: 1.5 }, 'whole number']]) assert.ok(wrong(real, { ...good, ...more }).includes(why), why);
const counts = { tries: 40, most: 41, ideas: [{ number: 1, tries: 3, made_up: 9, most: 4 }, { number: 2, tries: 4, made_up: 0, most: 4 }, { number: 3, tries: 0, made_up: 0, most: null }] };
assert.deepEqual(tries(counts, 1, false), { text: 'Number 4 for idea 1, and you allow 4; number 41 of all, and you allow 41.', full: null }); assert.equal(tries(counts, 1, true).full, 1); assert.equal(tries(counts, 2, false).full, 2); assert.equal(tries({ ...counts, most: 40 }, 3, false).full, 'all'); assert.equal(tries({ ...counts, most: 40 }, 3, true).full, null);
assert.deepEqual(tries({ ...counts, most: null }, null, false), { text: 'Number 41 of all.', full: null });
const parts = (state, ...events) => stages({ state }, events.map(([event, text]) => ({ event, text, state: text }))).map(([, , at]) => at);
assert.deepEqual([parts('running', ['begin']), parts('running', ['begin'], ['say', 'backtest of made_up']), parts('running', ['begin'], ['say', 'backtest of made_up'], ['tested']), parts('done', ['begin'], ['end', 'done']), parts('failed', ['begin'], ['say', 'backtest x'], ['end', 'failed'])], [['now', 'waits', 'waits'], ['done', 'now', 'waits'], ['done', 'done', 'now'], ['done', 'done', 'done'], ['done', 'waits', 'waits']]);
assert.deepEqual(own(told.after, 2), { place: 'run', name: '1' }); assert.deepEqual([own(told.after, 1), own({ jobs: [{ idea: 1, exam: 3, number: 4 }, { idea: 1, error: 'x', number: 5 }] }, 1)], [null, null]);

/* ---------- the page ---------- */
const { $, seen, said, asked, state, start, heard } = browser(folder, 'work.html', tmp, ''), to = async (hash) => { location.now = hash; heard.hashchange(); await rest(); }, tick = async () => { for (const does of [...state.ticks]) does(); await rest(); };
const base = { '/api/backup': { folder: '', logs: [], problems: [] }, '/api/work': told.before, '/api/rules/example/made_up': told.rules, '/api/rules/example/second': told.other };
state.answers = { ...base }; start(); await rest(60);
/* 1 The rules are there, and what the run would take. Nothing was sent. */
assert.deepEqual([said('problem'), seen('rules'), seen('watch'), seen('answer'), said('source')], ['', true, false, false, told.rules.source]); assert.ok(said('from').startsWith('An example.')); assert.deepEqual([$('to-watch').disabled, $('to-answer').disabled, $('run').disabled], [true, true, false]);
assert.deepEqual([said('run'), said('days-name'), said('tries'), seen('data-from')], ['Run on made-up days', 'Made-up days', 'Counted on its own, because the data is made up.', false]); const [a] = told.before.snapshots[0].coins; assert.deepEqual([$('first').value, $('last').value, $('wallet').value, $('stake').value, $('open').value], [a.first, a.last, 10000, 1000, 3]);
assert.ok(asked.every(([, sent]) => !sent)); const ticks = () => $('coins').all().filter((p) => p.tag === 'input');
const change = (id, value) => { $(id).value = value; $(id).onchange(); };
/* Run is off as long as the gate would refuse it, and the page says why */
change('last', '2099-01-01'); assert.deepEqual([$('run').disabled, said('ready').includes('data from')], [true, true]); change('last', a.last); assert.equal($('run').disabled, false);
ticks()[0].checked = false; ticks()[0].onchange(); assert.deepEqual([$('run').disabled, said('ready')], [true, 'Choose a coin.']); ticks()[0].checked = true; ticks()[0].onchange(); assert.equal($('run').disabled, false);
change('stake', ''); assert.equal($('run').disabled, true); change('stake', '1000');
change('idea', '2'); assert.deepEqual([said('tries'), said('whose')], ['Number 1 for idea 2, and you allow 5; made-up data is counted on its own.', 'Idea 2, WIF']);
/* Refused: the reason stays on the page, with the way to what is in the way */
const link = () => $('refused').all().find((p) => p.tag === 'a'); state.answers['/api/run'] = { error: 'Another run is going, and only one goes at a time. Nothing was started.', kind: 'busy', job: 7 }; await $('run').onclick();
assert.deepEqual([said('refused'), link().href, seen('rules'), $('run').disabled], ['Another run is going, and only one goes at a time. Nothing was started. Open run 7', '/backtest#7', true, false]);
state.answers['/api/run'] = { error: 'Idea 2 has used 5 tries, and you allow 5. Nothing was started.', kind: 'limit', idea: 2 }; await $('run').onclick(); assert.equal(link().href, '/research#2');
delete state.answers['/api/run']; await $('run').onclick(); assert.ok(said('refused').includes('the run may have started') && link().href === '/backtest');
/* The rules changed after they were opened: the new ones are shown, and nothing ran */
state.answers['/api/run'] = { error: 'These are not the rules that you read: they have changed since. Nothing was started.', kind: 'changed', rules: { ...told.other, name: 'made_up' } }; await $('run').onclick(); assert.ok(said('source') === told.other.source && said('refused').startsWith('These are not the rules that you read'));
state.answers['/api/run'] = { job: 1, again: false }; state.answers['/api/jobs/1?after=0'] = { ...told.job, state: 'running', steps: told.job.steps.slice(0, 2) }; const two = $('run').onclick(); assert.deepEqual([$('run').disabled, said('ready')], [true, 'Starting…']); await $('run').onclick(); /* pressed twice */ await two;
{ const runs = asked.filter(([url]) => url === '/api/run'), sent = JSON.parse(runs.at(-1)[1].body); assert.equal(runs.length, 5); assert.equal(runs.at(-1)[1].method, 'POST'); assert.deepEqual(sent, { place: 'example', name: 'made_up', fingerprint: told.other.fingerprint, first_day: a.first, last_day: a.last, newest: 0, snapshot: told.before.snapshots[0].name, pairs: [a.pair], stake_amount: 1000, wallet: 10000, max_open_trades: 3, idea: 2 }); } // where the rules are and what was read, never the rules
/* 2 It is watched: its stages first, and no figure of a run that isn't over */
await rest(); assert.deepEqual([location.hash, seen('watch'), said('watch-name'), seen('film'), seen('stop'), seen('see'), $('to-answer').disabled], ['#watch-1', true, 'Run 1 is going', false, true, false, true]); assert.equal($('stages').children.filter((li) => li.className === 'now').length, 1); assert.ok(document.activeElement === $('watch-name'));
$('stop').onclick(); assert.ok(seen('sure') && document.activeElement === $('no')); $('no').onclick(); assert.ok(!seen('sure') && document.activeElement === $('stop'));
state.answers['/api/jobs/1?after=2'] = { ...told.job, steps: told.job.steps.slice(2) }; state.answers['/api/runs/1'] = told.result; state.answers['/api/work'] = told.after; await tick();
assert.deepEqual([said('watch-name'), seen('film'), seen('stop'), seen('see'), $('to-answer').disabled], ['Run 1, day by day', true, false, true, false]); assert.deepEqual($('stages').children.map((li) => li.className), ['done', 'done', 'done']);
const now = () => $('now').children.map((d) => d.children[1].textContent), whole = now(); assert.deepEqual([whole[1], whole[2]], [money(told.result.trades.reduce((s, t) => s + t.profit, 0)), String(told.result.trades.length)]);
$('slider').value = '0'; $('slider').oninput({ target: $('slider') }); assert.equal(now()[2], '1'); $('play').onclick(); assert.equal(said('play'), 'Pause'); await tick(); assert.ok(Number(now()[2]) > 1); $('play').onclick(); assert.equal(said('play'), 'Play'); $('speed').onclick(); assert.equal(said('speed'), '3x');
/* 3 The answer: what the job says, and that a good result proves nothing */
$('see').onclick(); const end = told.job.steps.at(-1), sums = $('sums').children.map((d) => d.children[1].textContent); assert.ok(seen('answer') && document.activeElement === $('word')); assert.deepEqual(sums.slice(0, 3), [money(end.costs[1].profit), money(end.honest.holding), money(end.costs[2].profit)]);
assert.equal(said('word'), end.costs[1].profit > 0 ? 'Earned, but on days you know' : 'Lost money after costs'); assert.equal(said('reason').includes('proves nothing yet'), end.costs[1].profit > 0); assert.ok(said('reason').includes('Idea 2 has used 1 of 5 tries')); assert.equal($('all').href, '/backtest#1'); assert.deepEqual($('words').children.map((p) => p.textContent), told.result.words);
$('leave').onclick(); assert.ok(said('left').startsWith('Fine. Nothing is deleted'));
/* Change one thing: the rules of that run, which stay with their idea. The very same again is pointed out. */
state.answers['/api/rules/run/1'] = told.own; $('change').onclick(); await rest(); assert.deepEqual([location.hash, seen('rules'), said('from'), $('idea').disabled, seen('twin'), $('run').disabled], ['#run-1', true, 'The rules of run 1.', true, true, false]); assert.ok(said('twin').startsWith('Run 1 took just the same.')); assert.ok(said('tries').startsWith('Number 2 for idea 2'));
change('wallet', '9000'); assert.equal(seen('twin'), false); assert.equal(twin(told.after.jobs, told.own.source, 2, true, { ...told.own.settings, wallet: 9000 }), undefined);
/* An idea opens with the rules of its newest run, or says that it has none; then an example can be taken for it */
await to('#idea-2'); assert.deepEqual([said('source'), said('from')], [told.own.source, 'The rules of run 1.']); await to('#idea-1'); assert.deepEqual([seen('shown'), said('none').startsWith('There are no rules for idea 1 yet.')], [false, true]); await to('#example-second'); assert.deepEqual([seen('shown'), said('whose'), $('idea').disabled], [true, 'Idea 1, SOL', false]);
/* Rules with a mistake are shown with it, and Run stays off */
state.answers['/api/rules/example/second'] = { place: 'example', name: 'second', source: 'dsl 1\nlong when x', idea: null, settings: null, error: 'line 2: x isn’t known' }; await to('#example-made_up'); await to('#example-second'); assert.deepEqual([said('mistake'), $('run').disabled, $('code').open], ['These rules can’t run: line 2: x isn’t known.', true, true]);
/* Rules that can't be shown, and an app that doesn't answer */
state.answers['/api/rules/run/9'] = { error: 'These rules can’t be shown: nothing of an exam is shown' }; await to('#run-9'); assert.deepEqual([said('problem'), seen('shown')], ['These rules can’t be shown: nothing of an exam is shown', false]);
console.log('OK'); process.exit(0);
