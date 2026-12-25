/* What the pages may save and what they say (P10.3). Nothing here touches a page, so node can test it. */

const count = (n) => n.toLocaleString('en-US');
export const many = (n) => count(n) + (n === 1 ? ' try' : ' tries');

/* What goes along with an idea, or null as long as nothing can be saved: only a live price is right. */
export const along = (state, coin, price, tf) => state === 'live' && price > 0 ? { coin, price, candle: { s5: '5s', m1: '1m', m5: '5m' }[tf] } : null;

/* Where an idea is now. Only tries on real data count, and an exam is more than practice. */
export const where = (i) => i.exams ? 'Exam taken' : i.tries ? 'In practice' : 'Not tested';
export const next = (i) => (i.tries ? 'The record counts ' + many(i.tries) + ' for it.' : 'Your agent can write the rules now.')
  + (i.exams ? ' It took ' + (i.exams === 1 ? 'an exam' : count(i.exams) + ' exams') + ', so the exam days are no longer new for it.' : '')
  + (i.made_up ? ' On made-up data: ' + many(i.made_up) + '. That says nothing about the idea and doesn’t count.' : '');
export const total = (j) => 'The record counts ' + many(j.tries) + ' on real data in all' + (j.tries ? ', ' + count(j.without) + ' of them without a saved idea.' : '.');
export const lost = (j) => j.lost ? many(j.lost) + (j.lost === 1 ? ' names' : ' name') + ' an idea that isn’t in the log. So ideas are missing: restore them from your backup.' : '';

/* The first words of a reason */
export const short = (s) => { const line = s.split('\n')[0]; if (line.length <= 60) return line; const cut = line.slice(0, 60), at = cut.lastIndexOf(' '); return cut.slice(0, at > 30 ? at : 60) + '…'; };

/* The orange line about the backup (P10.4), or nothing if the last copy is good */
export const alarm = (s) => s.problems.length ? 'The last backup failed.' : !s.folder ? 'No backup folder is chosen. Your record exists only on this PC, unless you made a copy before.' : s.busy ? 'The backup is still running. Its drive may be asleep.' : '';
