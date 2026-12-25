/* What the Research page says about the runs of an idea (P10.7). Nothing here touches a page, so
   node can test it. Nothing here ranks runs: the best try is told only beside the luck line. */
import { count, money, some } from './runs.mjs';

export const REAL = 'After real costs';
export const result = (r) => r.costs?.find((c) => c.name === REAL);

/* The lines of the rules, without comments and without the name */
const rules = (source) => source.split('\n').map((l) => l.replace(/#.*/, '').replace(/\s+/g, ' ').trim()).filter((l) => l && !/^(dsl|strategy) /.test(l));

/* What is new against the run before it. runs: of one idea, newest first. */
export function changed(runs, i) {
  const now = runs[i], old = runs[i + 1];
  if (!old) return 'First version';
  const before = rules(old.source), after = rules(now.source), added = after.filter((l) => !before.includes(l)), gone = before.filter((l) => !after.includes(l));
  if (added.length) return 'Now: ' + added.join('; ');
  if (gone.length) return 'Without: ' + gone.join('; ');
  if (String(now.pairs) !== String(old.pairs)) return 'Same rules, other coins';
  return now.kind === old.kind ? String(now.days) === String(old.days) ? 'Same rules again' : 'Same rules, other days' : 'Same rules, now a ' + { backtest: 'backtest', hyperopt: 'search for values', verdict: 'verdict' }[now.kind];
}

/* The tries of a run from the steps of its file: `tuned` on some of the days, `whole` over all the
   tested days of a verdict. Only those are on the same days as the verdict and its luck line. */
export function dots(steps) {
  const found = { tuned: [], whole: [] }; let here = found.tuned;
  for (const s of steps) if (s.event === 'configurations') here = found.whole; else if (s.event === 'try') here.push(s.sharpe);
  return found;
}

const ratio = (v) => v.toFixed(2).replace('-', '−');
/* The sentence under the picture, and the figures beside it */
export function compared(run, { whole }) {
  if (!run.luck || !whole.length) return { text: 'There is no luck line for this run yet: it takes a finished verdict.', numbers: [] };
  const best = Math.max(...whole), { sharpe, trials } = run.luck, steps = result(run)?.sharpe;
  const text = 'The best white dot reached ' + ratio(best) + '. Luck alone could give about ' + ratio(sharpe) + (best > sharpe ? '. Being above the line is no proof: only new days can give that.' : ', so this is no evidence of an edge.');
  return { text, numbers: [['Best try', ratio(best)], ['Luck alone, about', ratio(sharpe)], ['Tries counted by then', count(trials)], ...(steps == null ? [] : [['Step by step, as judged', ratio(steps)]])] };
}

export const left = (used, most) => most == null ? 'No limit. It has used ' + some(used, 'try', 'tries') + '.' : some(used, 'try', 'tries') + ' used, ' + (used < most ? count(most - used) + ' left.' : 'none left. Now your agent has to ask you.');

/* About the human only: could they stand the deepest fall of this run? share: of the balance. */
export function live(run, budget, limit) {
  const share = run?.honest?.fall_share;
  if (share == null) return { title: 'Not known yet', text: 'It takes a finished backtest or verdict.', share: null, over: false };
  const over = share * 100 > limit, usdt = (v) => money(v).replace('+', '').replace(/\.\d+$/, '');
  return { title: over ? 'No, it fell past your limit' : 'Yes, it stayed within your limit', share, over,
    text: 'At its worst, ' + usdt(budget) + ' USDT would have lost ' + usdt(budget * share) + ' USDT. Your limit is ' + usdt(budget * limit / 100) + ' USDT.' };
}
