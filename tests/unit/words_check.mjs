/* P10.3: what the pages may save, and what they say. Run by test_market.py. */
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';

const { alarm, along, lost, next, short, total, where } = await import(pathToFileURL(process.argv[2]));
/* Only a live price is saved, and it is the one that was given, with the candle length of the page. */
for (const state of ['wait', 'none', undefined]) assert.equal(along(state, 'SOL', 100, 's5'), null);
assert.equal(along('live', 'SOL', 0, 's5'), null);
assert.deepEqual(['s5', 'm1', 'm5'].map((tf) => along('live', 'WIF', 0.4321, tf)), ['5s', '1m', '5m'].map((candle) => ({ coin: 'WIF', price: 0.4321, candle })));
/* Made-up tries are no practice, and an exam is shown as one. */
const i = { tries: 0, made_up: 0, exams: 0 };
assert.deepEqual([i, { ...i, made_up: 5 }, { ...i, tries: 1 }, { ...i, tries: 2, exams: 1 }, { ...i, exams: 1 }].map(where), ['Not tested', 'Not tested', 'In practice', 'Exam taken', 'Exam taken']);
assert.equal(next(i), 'Your agent can write the rules now.');
assert.equal(next({ ...i, made_up: 5 }), 'Your agent can write the rules now. On made-up data: 5 tries. That says nothing about the idea and doesn’t count.');
assert.equal(next({ tries: 1200, made_up: 0, exams: 1 }), 'The record counts 1,200 tries for it. It took an exam, so the exam days are no longer new for it.');
assert.equal(total({ tries: 0, without: 0 }), 'The record counts 0 tries on real data in all.');
assert.equal(total({ tries: 7, without: 4 }), 'The record counts 7 tries on real data in all, 4 of them without a saved idea.');
assert.equal(lost({ lost: 0 }), ''); assert.match(lost({ lost: 1 }), /^1 try names an idea/);
assert.deepEqual([short('one\ntwo'), short('word '.repeat(20)), short('x'.repeat(70))], ['one', 'word '.repeat(12).trim() + '…', 'x'.repeat(60) + '…']);
/* The orange line stays as long as there is no good copy. */
const good = { folder: 'E:\\Valain', problems: [], busy: false, logs: [] };
assert.equal(alarm(good), '');
assert.match(alarm({ ...good, folder: '' }), /^No backup folder is chosen/);
assert.equal(alarm({ ...good, problems: ['x'] }), 'The last backup failed.');
assert.equal(alarm({ ...good, problems: ['x'], folder: '' }), 'The last backup failed.');
assert.match(alarm({ ...good, busy: true }), /still running/);
console.log('OK');
