/* What the pages may save and what they say (P10.3). Nothing here touches a page, so node can test it. */

const count = (n) => n.toLocaleString('en-US');
export const many = (n) => count(n) + (n === 1 ? ' try' : ' tries');

/* What goes along with an idea, or null as long as nothing can be saved: only a live price is right. */
export const along = (state, coin, price, tf) => state === 'live' && price > 0 ? { coin, price, candle: { s5: '5s', m1: '1m', m5: '5m' }[tf] } : null;

/* The form of an idea (P10.14). Its fields become the lines of the reason: the name in live.html, how the line begins, what the page asks for if it is missing (nothing if it may stay empty), and whether it needs a number. */
export const LONGEST = 2000;   /* as in registry/ideas.py */
export const FIELDS = [
  ['saw', 'Saw', 'what you saw', true],
  ['who', 'Who acts, and why', 'who is forced or tempted to act, and why'],
  ['then', 'Should happen', 'what should happen next, and within how long', true],
  ['wrong', 'Wrong if', 'what result would prove you wrong'],
  ['not', 'Should not work when'],
  ['boring', 'Boring explanations'],
];
/* What the test data has, and the coins of the page without practice days (D-033). test_market.py compares them with the list of pairs. */
export const DATA = { candles: 'today', volume: 'today', funding: 'today', 'buyers minus sellers': 'later', 'open interest': 'never', 'forced closes': 'never', 'waiting orders': 'never' };
export const OFF = { ETH: 'ETH isn’t in the test data.', WIF: 'WIF has no practice days: it was listed after they end.' };

/* Can it be tested? Only the data and the coin decide. */
export function badge(coin, data) {
  if (!data.length) return { state: 'none', sign: '?', name: 'Not known yet', why: 'Tick the data that the idea needs.' };
  const never = data.filter((d) => DATA[d] === 'never'), later = data.some((d) => DATA[d] === 'later'), off = OFF[coin];
  const why = [never.length ? 'There is no test data about ' + never.join(' or ') + '.' : '', later ? 'Buyers minus sellers waits for P10.8 and P10.9.' : '', off ?? ''].filter(Boolean).join(' ');
  if (never.length) return { state: 'never', sign: '✕', name: 'Can’t be tested', why };
  if (later) return { state: 'later', sign: '…', name: 'Not yet' + (off ? ', and not on ' + coin : ''), why };
  if (off) return { state: 'off', sign: '✕', name: 'Not on ' + coin, why: why + ' The same rule can only be tried on BTC and SOL.' };
  return { state: 'today', sign: '✓', name: 'Can be tested today', why: coin + ' has practice days with all of this data.' };
}

/* A line break inside a field would let it begin a line of its own, with any label. */
const clean = (s) => s.replace(/[\n\v\f\r\x1c-\x1e\x85\u2028\u2029]+/g, ' ').trim();
/* The text that is saved: a line for each field that is filled in, then the data and the answer of the badge */
export function reason(coin, typed, data) {
  const lines = FIELDS.map(([name, label]) => [label, clean(typed[name])]), { name, why } = badge(coin, data);
  if (data.length) lines.push(['Data needed', data.join(', ')], ['Can it be tested', name + '. ' + why]);
  return lines.filter(([, said]) => said).map(([label, said]) => label + ': ' + said).join('\n');
}
/* The parts of a text that the form wrote: [label, said] of each line. Nothing for any other text: every line must begin with a label, in the order of the form, and none that the form asks for may be missing. */
const LABELS = [...FIELDS.map(([, label]) => label), 'Data needed', 'Can it be tested'];
export function parts(text) {
  const found = text.split('\n').map((line) => [LABELS.findIndex((label) => line.startsWith(label + ': ')), line]), order = found.map(([k]) => k);
  if (order.some((k, i) => k < 0 || (i && k <= order[i - 1])) || LABELS.some((_, k) => (!FIELDS[k] || FIELDS[k][2]) && !order.includes(k))) return null;
  return found.map(([k, line]) => [LABELS[k], line.slice(LABELS[k].length + 2)]);
}
/* Letters as the server counts them: an emoji is one, though it takes two places in a text here */
export const left = (text) => LONGEST - [...text].length;
export const room = (n) => n < 0 ? count(-n) + (n === -1 ? ' letter' : ' letters') + ' too many' : count(n) + ' of ' + count(LONGEST) + ' letters left. The labels and the badge count too.';
/* What keeps the idea from being saved, or nothing */
export function missing(live, typed, data, n) {
  const parts = FIELDS.filter(([, , asked]) => asked).flatMap(([name, , asked, number]) => { const said = clean(typed[name]); return !said ? [asked + (number ? ', with a number' : '')] : number && !/\d/.test(said) ? ['a number in ' + asked] : []; }).concat(data.length ? [] : ['the data it needs']);
  return [parts.length ? 'Still missing: ' + parts.join('; ') + '.' : '', n < 0 ? 'The text is too long. Nothing is cut for you, so shorten it.' : '', live ? '' : 'Without a live price nothing can be saved.'].filter(Boolean).join(' ');
}

/* Where an idea is now. Only tries on real data count, and an exam is more than practice. */
export const where = (i) => i.exams ? 'Exam taken' : i.tries ? 'In practice' : 'Not tested';
/* fresh: it is known that no run of it began. A run that failed early counts no try. */
export const next = (i, fresh) => (i.tries ? 'The record counts ' + many(i.tries) + ' for it.' : 'No try on real data is counted yet.' + (fresh && !i.exams && !i.made_up ? ' Your agent can write the rules now.' : ''))
  + (i.exams ? ' It took ' + (i.exams === 1 ? 'an exam' : count(i.exams) + ' exams') + ', so the exam days are no longer new for it.' : '')
  + (i.made_up ? ' On made-up data: ' + many(i.made_up) + '. That says nothing about the idea and doesn’t count.' : '');
export const total = (j) => 'The record counts ' + many(j.tries) + ' on real data in all' + (j.tries ? ', ' + count(j.without) + ' of them without a saved idea.' : '.');
export const lost = (j) => j.lost ? many(j.lost) + (j.lost === 1 ? ' names' : ' name') + ' an idea that isn’t in the log. So ideas are missing: restore them from your backup.' : '';

/* The first words of a reason */
export const short = (s) => { const line = s.split('\n')[0]; if (line.length <= 60) return line; const cut = line.slice(0, 60), at = cut.lastIndexOf(' '); return cut.slice(0, at > 30 ? at : 60) + '…'; };

/* The orange line about the backup (P10.4), or nothing if the last copy is good */
export const alarm = (s) => s.problems.length ? 'The last backup failed.' : !s.folder ? 'No backup folder is chosen. Your record exists only on this PC, unless you made a copy before.' : s.busy ? 'The backup is still running. Its drive may be asleep.' : '';
