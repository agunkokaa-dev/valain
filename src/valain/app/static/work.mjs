/* What the page "Work on an idea" works out (P10.26). Nothing here touches a page, so node can test it. */
import { coins, count, money, some, span } from './runs.mjs';

/* What the address names: an example, a draft of an agent, an earlier run whose rules are shown, a saved idea, or a run to watch */
export const place = (hash) => { const m = /^#(example|draft|run|idea|watch)-([a-z0-9_]{1,60})$/.exec(hash); return m && (m[1] === 'example' || /^[1-9]\d{0,8}$/.test(m[2])) ? { place: m[1], name: m[2] } : null; };

/* The days on which all of these coins have practice data, or null if there is none */
export function common(list) {
  if (!list.length) return null; const first = list.map((c) => c.first).sort().at(-1), last = list.map((c) => c.last).sort()[0];
  return first <= last ? [first, last] : null;
}
/* What is ticked at first: the coins with data on all of 2021 to 2023, as in the check of P7.12, so that a run can be compared with its random rules. Otherwise all coins that have days in common. */
const WHOLE = ['2021-01-01', '2023-12-31'];
export function first(snapshot) {
  const free = (snapshot?.coins ?? []).filter((c) => !c.why), long = free.filter((c) => c.first <= WHOLE[0] && c.last >= WHOLE[1]);
  if (long.length && !snapshot.made_up) return { pairs: long.map((c) => c.pair), days: WHOLE };
  const some_ = common(free) ? free : free.slice(0, 1); return { pairs: some_.map((c) => c.pair), days: common(some_) ?? ['', ''] };
}

/* Why Run is off, or nothing. The gate checks all of it again. */
export function wrong(snapshot, { pairs, days: [from, to], stake_amount, wallet, max_open_trades }) {
  const mine = (snapshot?.coins ?? []).filter((c) => pairs.includes(c.pair)), all = common(mine);
  if (!mine.length) return 'Choose a coin.';
  if (!from || !to) return 'Choose the first and the last day.';
  if (to < from) return 'The last day is before the first one.';
  if (!all) return coins(pairs) + ' have no day in common.';
  if (from < all[0] || to > all[1]) return (mine.length === 1 ? coins(pairs) + ' has' : coins(pairs) + ' all have') + (snapshot.made_up ? ' data from ' : ' practice days from ') + span(all) + ' only.';
  if (!(wallet > 0 && stake_amount > 0)) return 'The wallet and the amount per trade must be more than 0.';
  if (stake_amount > wallet * .99) return 'One trade can take at most 99% of the wallet.';
  return Number.isInteger(max_open_trades) && max_open_trades > 0 ? '' : 'The number of open trades must be a whole number from 1 on.';
}

/* Which try this would be. full: the limit that holds it back, if any: an idea's number, or 'all' */
export function tries(told, idea, made_up) {
  const own = told.ideas.find((i) => i.number === idea), used = own ? own[made_up ? 'made_up' : 'tries'] : 0, said = [];
  if (own) said.push('Number ' + count(used + 1) + ' for idea ' + idea + (own.most == null ? '' : ', and you allow ' + count(own.most)));
  if (made_up) said.push(own ? 'made-up data is counted on its own' : 'Counted on its own, because the data is made up'); else said.push((own ? 'number ' : 'Number ') + count(told.tries + 1) + ' of all' + (told.most == null ? '' : ', and you allow ' + count(told.most)));
  return { text: said.join('; ') + '.', full: !made_up && told.most != null && told.tries >= told.most ? 'all' : own && own.most != null && used >= own.most ? idea : null };
}

/* An ended backtest that took just the same: to run it again would use a try for an answer that is known */
export const twin = (jobs, source, idea, made_up, c) => jobs.find((j) => j.kind === 'backtest' && j.state === 'done' && j.source === source && j.idea === idea && j.made_up === made_up && String([...j.pairs].sort()) === String([...c.pairs].sort()) && String(j.days) === String(c.days) && ['stake_amount', 'wallet', 'max_open_trades'].every((k) => j[k] === c[k]));

/* The rules that belong to an idea already: the newest draft, or those of its newest run if that came later */
export const own = (told, idea) => { const j = told.jobs.find((x) => !x.error && !x.exam && x.idea === idea), d = told.drafts.find((x) => x.idea === idea); return d && (!j || d.time >= j.time) ? { place: 'draft', name: String(d.number) } : j ? { place: 'run', name: String(j.number) } : null; };
/* A draft for the same idea that came in after these rules were opened, whatever they are. Without an idea only one of the same name takes the place of a draft. The app checks it again: _newer() in work.py */
export const newer = (told, shown, idea, known) => { const draft = shown?.place === 'draft', of = draft ? shown.idea : shown?.idea ?? idea ?? null; return told.drafts.find((d) => d.number > known && d.idea === of && (of !== null || (draft && d.strategy === shown.strategy))) ?? null; };
/* What an agent has to know to write the rules of an idea */
export const asked = (idea) => 'Read idea ' + idea + ' in Valain (list_ideas). Write it in the strategy language and hand it in with hand_in_draft, idea=' + idea + '. Name in `added` every part that the idea doesn’t say. Start no run: I read the rules in the app first.';

/* The plain words as rows of a table. A part with several rules has its name once, and says how they are joined. from: only what the agent says it added. Of the rest it says nothing, so the page doesn't either */
export const rows = (parts, draft) => parts.flatMap((p) => p.lines.map((l, i) => ({ part: i ? '' : p.label, span: p.lines.length, word: i ? { all: 'and', any: 'or' }[p.how] ?? '' : '', text: l.text, from: draft && l.added ? 'Agent' : '' })));

/* The three parts of a backtest, from the steps of its file: [name, what is said about it, done | now | waits] */
export function stages(job, steps) {
  const at = job.state !== 'running' && steps.at(-1)?.state === 'done' ? 3 : steps.some((s) => s.event === 'tested') ? 2 : steps.some((s) => s.event === 'say' && /^backtest/.test(s.text)) ? 1 : 0, ended = job.state !== 'running' && at < 3;
  return [['Check the rules', 'No peeking ahead'], ['Trade the old days', 'Once at real costs, once at double fees'], ['Save', 'One try counted']].map(([name, done], i) => [name, i < at ? done : i > at ? 'Waits' : ended ? 'Ended here' : 'Working', i < at ? 'done' : i === at && !ended ? 'now' : 'waits']);
}

/* The last trades until a day, one line each */
export const lines = (trades, until, most = 6) => trades.filter((t) => t.day <= until).slice(-most).map((t) => ({ won: t.profit > 0, text: t.closed.slice(0, 10) + '  ' + coins([t.pair]).padEnd(5) + ' ' + t.side.padEnd(5) + ' ' + money(t.profit).padStart(10) + '  ' + t.exit }));
export const about = (told, idea) => { const i = told.ideas.find((x) => x.number === idea); return i ? 'Idea ' + idea + ', ' + i.coin : ''; };
export const when = (job) => (job.made_up ? 'Made-up data, ' : 'Practice days, ') + span(job.days) + ', ' + some(job.pairs.length, 'coin', 'coins') + ': ' + coins(job.pairs) + '.';
