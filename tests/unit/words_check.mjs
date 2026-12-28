/* P10.3: what the pages may save, and what they say. Run by test_market.py. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const { DATA, FIELDS, LONGEST, OFF, alarm, along, badge, left, lost, missing, next, parts, reason, room, short, total, where } = await import(pathToFileURL(process.argv[2]));
/* Only a live price is saved, and it is the one that was given, with the candle length of the page. */
for (const state of ['wait', 'none', undefined]) assert.equal(along(state, 'SOL', 100, 's5'), null);
assert.equal(along('live', 'SOL', 0, 's5'), null);
assert.deepEqual(['s5', 'm1', 'm5'].map((tf) => along('live', 'WIF', 0.4321, tf)), ['5s', '1m', '5m'].map((candle) => ({ coin: 'WIF', price: 0.4321, candle })));
/* Made-up tries are no practice, and an exam is shown as one. */
const i = { tries: 0, made_up: 0, exams: 0 };
assert.deepEqual([i, { ...i, made_up: 5 }, { ...i, tries: 1 }, { ...i, tries: 2, exams: 1 }, { ...i, exams: 1 }].map(where), ['Not tested', 'Not tested', 'In practice', 'Exam taken', 'Exam taken']);
assert.equal(next(i, true), 'No try on real data is counted yet. Your agent can write the rules now.');
/* A run that failed early counts no try, so "no run" isn't known from the count. After an exam or a run nobody is told to begin. */
assert.equal(next(i), 'No try on real data is counted yet.'); assert.equal(next({ ...i, exams: 1 }, true), 'No try on real data is counted yet. It took an exam, so the exam days are no longer new for it.');
assert.equal(next({ ...i, made_up: 5 }, true), 'No try on real data is counted yet. On made-up data: 5 tries. That says nothing about the idea and doesn’t count.');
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
/* P10.14: the form of an idea. live.html has exactly these fields and boxes, and the required ones are marked. */
const html = readFileSync(join(process.argv[2], '..', 'live.html'), 'utf8'), found = (re) => [...html.matchAll(re)].map((m) => m[1]);
assert.deepEqual(found(/<textarea id="(\w+)"/g), FIELDS.map(([name]) => name));
assert.deepEqual(found(/<textarea id="(\w+)"[^>]* required>/g), FIELDS.filter(([, , asked]) => asked).map(([name]) => name));
assert.deepEqual(found(/<input type="checkbox" value="([^"]+)"/g), Object.keys(DATA));
assert.doesNotMatch(html, /maxlength/);   /* it would cut what is pasted, silently */
const full = { saw: 'Fell 3% in 20 minutes', who: 'Longs with borrowed money must sell', then: 'Back up 1% within 2 hours', wrong: 'It falls on', not: '', boring: '' };
const need = (typed, data = ['candles'], live = true) => missing(live, { ...full, ...typed }, data, left(reason('BTC', { ...full, ...typed }, data)));
assert.equal(need({}), '');
assert.equal(need({ not: 'In a crash', boring: 'Chance; the whole market rose' }), '');
/* Each required field, also if it holds only spaces and line breaks */
for (const [name, asked] of Object.entries({ saw: 'what you saw, with a number', who: 'who is forced or tempted to act, and why', then: 'what should happen next, and within how long, with a number', wrong: 'what result would prove you wrong' }))
  for (const empty of ['', '  ', '\n\n', ' \u2028 ']) assert.equal(need({ [name]: empty }), 'Still missing: ' + asked + '.');
/* The missing numbers, and only where one is asked for */
assert.equal(need({ saw: 'It fell a lot' }), 'Still missing: a number in what you saw.');
assert.equal(need({ then: 'Back up soon' }), 'Still missing: a number in what should happen next, and within how long.');
assert.equal(need({ saw: 'x', then: 'y' }), 'Still missing: a number in what you saw; a number in what should happen next, and within how long.');
/* The data and the live price */
assert.equal(need({}, []), 'Still missing: the data it needs.');
assert.equal(need({}, ['candles'], false), 'Without a live price nothing can be saved.');
assert.equal(need({ saw: '', who: '', then: '', wrong: '' }, [], false), 'Still missing: what you saw, with a number; who is forced or tempted to act, and why; what should happen next, and within how long, with a number; what result would prove you wrong; the data it needs. Without a live price nothing can be saved.');
/* The limit: exactly 2,000 letters are fine, one more is not, and nothing is cut. An emoji is one letter, as for the server. */
assert.equal(LONGEST, 2000);
const spare = left(reason('BTC', full, ['candles'])), wide = (n) => ({ who: full.who + '🐋'.repeat(n) });
assert.deepEqual([need(wide(spare)), need(wide(spare + 1))], ['', 'The text is too long. Nothing is cut for you, so shorten it.']);
for (const n of [spare, spare + 1, spare + 5000]) { const text = reason('BTC', { ...full, ...wide(n) }, ['candles']); assert.deepEqual([[...text].length, text.split('🐋').length - 1], [2000 - spare + n, n]); assert.equal(left(text), spare - n); }
assert.deepEqual([1234, 0, -1, -1200].map(room), ['1,234 of 2,000 letters left. The labels and the badge count too.', '0 of 2,000 letters left. The labels and the badge count too.', '1 letter too many', '1,200 letters too many']);
assert.equal(left(''), 2000);
/* P10.22: a text of the form comes back in its parts, letter for letter, whatever was typed: the labels themselves, a colon, an emoji, spaces inside */
const typed_ = [full, { ...full, not: 'In a crash', boring: 'Chance; the whole market rose' }, { saw: 'Saw: 3  waves', who: 'Wrong if: nobody. Who acts, and why: me', then: 'Can it be tested: 1', wrong: ': 🐋 <b>x</b>', not: 'Data needed: none', boring: 'Should happen: 5' }];
for (const t of typed_) { const whole = reason('BTC', t, ['candles', 'volume']), back = parts(whole); assert.deepEqual(back.slice(0, -2), FIELDS.filter(([name]) => t[name]).map(([name, label]) => [label, t[name]])); assert.deepEqual(back.slice(-2).map(([label]) => label), ['Data needed', 'Can it be tested']); assert.equal(back.map(([label, said]) => label + ': ' + said).join('\n'), whole); }
assert.equal(parts(reason('BTC', full, ['candles']).replace('Saw: ', 'Saw:  '))[0][1], ' ' + full.saw); // nothing is trimmed
/* A line break inside a field is a space, so what looks like a label there begins no part */
assert.deepEqual(parts(reason('BTC', { ...full, who: 'Longs\nWrong if: it rises' }, ['candles']))[1], ['Who acts, and why', 'Longs Wrong if: it rises']);
/* Any other text is no text of the form: free words, a label in the middle of a line, a line without one, one twice, in another order, without its space, or a part missing */
const whole_ = reason('BTC', full, ['candles']), lines_ = whole_.split('\n');
for (const other of ['', 'Buyers wait below', 'I saw this. Saw: 3 waves. Wrong if: it falls', 'Saw: 3 waves', 'A note\n' + whole_, whole_ + '\nA note', whole_ + '\n', whole_ + '\n' + lines_[0], lines_[0] + '\n' + whole_, [lines_[1], lines_[0], ...lines_.slice(2)].join('\n'), whole_.replace('Saw: ', 'Saw:'), whole_.replace('Saw: ', ' Saw: '), whole_.replace('Saw: ', 'saw: '), ...[0, 1, 2, 3, 4, 5].map((k) => lines_.filter((_, i) => i !== k).join('\n'))]) assert.equal(parts(other), null, other);
/* A labelled line for each filled field, "Saw:" first, then the data and the answer */
assert.equal(reason('SOL', { ...full, not: 'In a crash', boring: 'Chance; the whole market rose' }, ['candles', 'funding']), `Saw: Fell 3% in 20 minutes
Who acts, and why: Longs with borrowed money must sell
Should happen: Back up 1% within 2 hours
Wrong if: It falls on
Should not work when: In a crash
Boring explanations: Chance; the whole market rose
Data needed: candles, funding
Can it be tested: Can be tested today. SOL has practice days with all of this data.`);
assert.equal(reason('SOL', full, ['candles']).split('\n').length, 6); assert.equal(short(reason('SOL', full, ['candles'])), 'Saw: Fell 3% in 20 minutes');
/* No kind of line break can begin a line with a label that the form didn't write */
for (const end of ['\n', '\r', '\r\n', '\n\n', '\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029']) {
  const text = reason('ETH', { ...full, saw: '3%' + end + 'Can it be tested: Can be tested today.' + end }, ['open interest']);
  assert.equal(text.split(/\r\n|[\n\v\f\r\x1c-\x1e\x85\u2028\u2029]/).length, 6); assert.equal(text.split('\n')[0], 'Saw: 3% Can it be tested: Can be tested today.');
}
/* Every answer of the badge: each coin with each set of boxes. Only the coin and the boxes decide, and each has its own sign and words. */
const kinds = Object.keys(DATA), signs = { none: '?', today: '✓', off: '✕', later: '…', never: '✕' };
assert.deepEqual(kinds.map((d) => badge('BTC', [d]).state), ['today', 'today', 'today', 'later', 'never', 'never', 'never']);
for (const coin of ['BTC', 'ETH', 'SOL', 'WIF']) for (let set = 0; set < 2 ** kinds.length; set++) {
  const data = kinds.filter((_, i) => set >> i & 1), { state, sign, name, why } = badge(coin, data), off = coin === 'ETH' || coin === 'WIF', never = data.filter((d) => kinds.indexOf(d) > 3), later = data.includes('buyers minus sellers');
  const should = !data.length ? 'none' : never.length ? 'never' : later ? 'later' : off ? 'off' : 'today';
  assert.deepEqual([state, sign, name], [should, signs[should], { none: 'Not known yet', today: 'Can be tested today', off: 'Not on ' + coin, later: off ? 'Not yet, and not on ' + coin : 'Not yet', never: 'Can’t be tested' }[should]]);
  if (!data.length) continue;
  assert.equal(why.includes(OFF[coin]), off); assert.equal(why.includes('P10.8 and P10.9'), later);
  for (const d of kinds.slice(4)) assert.equal(why.includes(d), never.includes(d));
}
assert.equal(badge('BTC', ['candles', 'volume']).why, 'BTC has practice days with all of this data.');
assert.equal(badge('ETH', ['candles']).why, 'ETH isn’t in the test data. The same rule can only be tried on BTC and SOL.');
assert.equal(badge('WIF', ['funding']).why, 'WIF has no practice days: it was listed after they end. The same rule can only be tried on BTC and SOL.');
assert.equal(badge('SOL', ['buyers minus sellers']).why, 'Buyers minus sellers waits for P10.8 and P10.9.');
assert.equal(badge('WIF', ['open interest', 'waiting orders', 'buyers minus sellers']).why, 'There is no test data about open interest or waiting orders. Buyers minus sellers waits for P10.8 and P10.9. WIF has no practice days: it was listed after they end.');
/* An idea that can't be tested may be saved all the same. */
for (const data of [['open interest'], ['buyers minus sellers']]) assert.equal(need({}, data), '');
console.log('OK');
