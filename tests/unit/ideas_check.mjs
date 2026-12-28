/* P10.22: runs the script of ideas.html in a stand-in for the browser (browser.mjs): the claim of an idea in its parts, beside what its runs said.
   Run by test_research.py, which gives the answer of /api/research with an idea and its runs. How a text is taken apart is in words_check.mjs. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { browser } from './browser.mjs';

const [folder, tmp] = process.argv.slice(2), told = JSON.parse(readFileSync(join(tmp, 'told.json'), 'utf8')), load = (name) => import(pathToFileURL(join(folder, name))), { FIELDS, reason } = await load('words.mjs'), { money } = await load('runs.mjs');
const wait = setTimeout, rest = () => new Promise((r) => wait(r, 20)), good = { '/api/backup': { folder: '', logs: [], problems: [] } }, runs = told.runs.filter((r) => r.idea === 1), done = (r) => r.costs[1].profit; // of the three, the one after real costs
/* Idea 1 is an older free text with three runs. Idea 2 is written by the form and has no run, idea 3 took an exam, and the files of its runs are gone. */
const typed = { saw: 'Saw: 3 waves', who: 'Longs <b>must</b> sell 🐋', then: 'Up 1% within 2 hours. Wrong if: not', wrong: 'It falls on', not: '', boring: 'Chance' }, form = reason('SOL', typed, ['candles']), old = 'Buyers wait below.\nSaw: nothing else, I think. Wrong if: it falls', idea = (number, more) => ({ ...told.ideas[0], number, tries: 0, made_up: 0, exams: 0, ...more });
const ideas = () => [idea(1, { reason: old, tries: 4, made_up: 2 }), idea(2, { reason: form }), idea(3, { reason: 'An exam', tries: 30, exams: 1 })], counted = { tries: 40, made_up: 2, without: 6, lost: 0 };
const { $, seen, asked, state, start, said, page } = browser(folder, 'ideas.html', tmp, '');
/* The runs take longer: the ideas are there before them */
state.answers = { ...good, '/api/ideas': { ...counted, ideas: ideas() }, '/api/research': told }; let come; const real = globalThis.fetch; globalThis.fetch = async (url, how) => { if (url === '/api/research') await new Promise((r) => { come = r; }); return real(url, how); };
start(); await rest(); assert.deepEqual([said('problem'), seen('two'), said('name'), said('unsaid')], ['', true, 'Idea 3', 'Looking for its runs…']);
const row = (n) => $('rows').children.find((r) => r.textContent.startsWith(n + '. ')).children[0].children[0], choose = (n) => { row(n).focus(); row(n).onclick(); assert.ok(document.activeElement === row(n)); }, claim = () => $('claim').children.map((d) => d.children.map((c) => c.textContent)), results = () => $('said').children.map((li) => li.children.slice(0, 2).map((c) => c.textContent)); choose(1); come(); await rest(); assert.ok(document.activeElement === row(1)); // the runs come and take nothing away
/* The older text is shown whole, and beside it each of its runs, newest first, with its result and a link to it */
assert.deepEqual([said('name'), said('reason'), seen('claim'), claim()], ['Idea 1', old, false, []]);
assert.deepEqual(results(), runs.map((r) => ['Run ' + r.number + ' ' + { backtest: 'Backtest', hyperopt: 'Search for values', verdict: 'Verdict' }[r.kind] + ' on made-up data', r.kind === 'hyperopt' ? 'No result of its own' : money(done(r)) + ' USDT'])); assert.deepEqual([runs.length, $('said').all().filter((c) => c.tag === 'a').map((a) => a.href)], [3, runs.map((r) => '/backtest#' + r.number)]);
for (const r of runs) assert.equal($('said').textContent.includes('Just holding: ' + money(r.honest?.holding ?? NaN) + ' USDT'), r.honest?.holding != null);
assert.deepEqual([said('next').startsWith('The record counts 4 tries for it. On made-up data: 2 tries.'), said('unsaid'), seen('fits'), said('fits'), seen('copy')], [true, 'After real costs. A good result on days you know is no proof.', true, 'Only you can say if this fits what you wrote.', false]);
/* The text of the form comes back in its parts, letter for letter, and without a run nothing is said about one */
choose(2); assert.deepEqual([claim().slice(0, -2), claim().at(-2), said('reason'), seen('claim')], [FIELDS.filter(([name]) => typed[name]).map(([name, label]) => [label, typed[name]]), ['Data needed', 'candles'], '', true]); assert.deepEqual($('claim').children.filter((d) => d.className === 'wrong').map((d) => d.children[1].textContent), ['It falls on']);
assert.equal(claim().map(([label, words]) => label + ': ' + words).join('\n'), form); assert.ok(!$('claim').all().some((c) => c.tag === 'b')); // text only, never HTML
assert.deepEqual([said('next'), seen('said'), results(), said('unsaid'), seen('fits'), seen('copy'), said('copy')], ['No run on real data yet. Your agent can write the rules now.', false, [], '', false, true, 'Copy for my agent']);
let copied = null; Object.defineProperty(globalThis, 'navigator', { value: { clipboard: { writeText: async (text) => { copied = text; } } }, configurable: true }); await $('copy').onclick(); assert.ok(copied.startsWith('Read idea 2 in Valain') && copied.includes('Give idea=2 with every run')); assert.equal(said('copy'), 'Copied, paste it in Claude Code'); choose(1); choose(2); assert.equal(said('copy'), 'Copy for my agent');
/* An exam: only that it was taken. No run of it is in the answer, so there is no result, and no sentence about one. */
choose(3); assert.deepEqual([said('next'), seen('said'), said('unsaid'), seen('fits'), seen('copy')], ['The record counts 30 tries for it. It took an exam, so the exam days are no longer new for it.', false, 'The files of its runs aren’t on this PC, so their results can’t be shown.', false, false]);
const tabs = () => $('tabs').children.map((b) => b.textContent), tab = (name) => $('tabs').children.find((b) => b.textContent.startsWith(name)); assert.deepEqual(tabs(), ['All 3', 'Not tested 1', 'In practice 1', 'Exam taken 1']); tab('Not tested').onclick(); assert.deepEqual([$('rows').children.length, said('name'), document.activeElement === tab('Not tested')], [1, 'Idea 2', true]);
assert.equal(said('total'), 'The record counts 40 tries on real data in all, 6 of them without a saved idea.'); assert.deepEqual(asked.map(([url]) => url).filter((url) => url !== '/api/backup').sort(), ['/api/ideas', '/api/research']);
/* The six steps are gone: they were the same for almost every idea */
assert.ok(!page.all().some((c) => c.kept.id === 'path') && !page.textContent.includes('How far it got'));
globalThis.fetch = real;

/* The same page again, opened anew with other answers */
let nth = 0; const open = async (answers) => { const b = browser(folder, 'ideas.html', join(tmp, 'again' + (nth += 1)), ''); b.state.answers = { ...good, ...answers }; b.start(); await rest(); return b; }, none = { ideas: [], tries: 0, made_up: 0, without: 0, lost: 0 };
/* Empty: the first sentence says how an idea gets there, and nothing else is offered */
{ const b = await open({ '/api/ideas': none, '/api/research': { ...told, ...none, runs: [] } }); assert.deepEqual([b.said('problem'), b.said('none'), b.seen('two'), b.seen('tabs'), b.said('total')], ['', 'No ideas yet.', false, false, 'The record counts 0 tries on real data in all.']); const first = b.page.querySelector('main p').textContent; assert.ok(first.startsWith('An idea gets here from the form beside the live chart'), first); }
/* Runs that are going on, failed or stopped have no result yet, so nothing is said to fit */
{ const b = await open({ '/api/ideas': { ...counted, ideas: [idea(1, { reason: form, tries: 3 })] }, '/api/research': { ...told, runs: ['running', 'failed', 'stopped'].map((s, i) => ({ ...runs.at(-1), number: 9 - i, state: s, costs: [], honest: null, made_up: false })) } }); assert.deepEqual([b.$('said').children.map((li) => li.children.slice(0, 2).map((c) => c.textContent)), b.seen('fits'), b.said('unsaid')], [[['Run 9 Backtest', 'Going on now'], ['Run 8 Backtest', 'Failed'], ['Run 7 Backtest', 'Stopped']], false, '']); }
{ const b = await open({ '/api/ideas': { ...counted, ideas: [idea(1, { reason: form, tries: 3 })] }, '/api/research': { ...told, runs } }); assert.equal(b.said('fits'), 'Only you can say if this fits “Wrong if”.'); }
/* The runs can't be had: the ideas stay, and the page says why. Without the ideas it says only that. */
{ const b = await open({ '/api/ideas': { ...counted, ideas: ideas() }, '/api/research': { error: 'The record can’t be read: x' } }); assert.deepEqual([b.seen('two'), b.said('unsaid'), b.seen('said')], [true, 'Its runs can’t be shown: The record can’t be read: x.', false]); }
{ const b = await open({ '/api/ideas': { error: 'The record can’t be read: y' }, '/api/research': { error: 'x' } }); assert.deepEqual([b.said('problem'), b.seen('two')], ['The record can’t be read: y', false]); }
console.log('OK');
