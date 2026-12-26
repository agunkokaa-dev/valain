/* What the Research page says about the runs of an idea (P10.7). Nothing here touches a page, so
   node can test it. Nothing here ranks runs: the best try is told only beside the luck line. */
import { count, money, ranges, some, ticks } from './runs.mjs';

export const REAL = 'After real costs';
export const result = (r) => r.costs?.find((c) => c.name === REAL);

/* The lines of the rules, without comments and without the name */
const rules = (source) => source.split('\n').map((l) => l.replace(/#.*/, '').replace(/\s+/g, ' ').trim()).filter((l) => l && !/^(dsl|strategy) /.test(l));

/* What is new against the run before it. runs: of one idea, newest first. */
export function changed(runs, i) {
  const now = runs[i], old = runs[i + 1];
  if (!old) return 'First version';
  const part = (l) => l.match(/^(let \w+|exit \w+|\w*)/)[0]; // of two versions of one rule only the new one is told
  const before = rules(old.source), after = rules(now.source), added = after.filter((l) => !before.includes(l));
  const gone = before.filter((l) => !after.includes(l) && !added.some((a) => part(a) === part(l)));
  const other = (...keys) => keys.some((k) => JSON.stringify(now[k]) !== JSON.stringify(old[k]));
  const said = [added.length && 'Now: ' + added.join('; '), gone.length && 'Without: ' + gone.join('; ')].filter(Boolean);
  const more = [
    other('made_up') ? now.made_up ? 'on made-up data' : 'on real data' : other('snapshot') && 'other data',
    other('pairs') && 'other coins', other('stake_amount', 'wallet', 'max_open_trades') && 'other amounts',
    other('kind') ? 'now a ' + { backtest: 'backtest', hyperopt: 'search for values', verdict: 'verdict' }[now.kind] : other('days') && 'other days',
  ].filter(Boolean).join(', ');
  return said.length ? said.join('. ') + (more && '. Also ' + more) : 'Same rules' + (more ? ', ' + more : ' again');
}

/* The tries of a run from the steps of its file: `tuned` on some of the days, `whole` over all the
   tested days of a verdict. Only those are on the same days as the verdict and its luck line. */
export function dots(steps) {
  const found = { tuned: [], whole: [] }; let here = found.tuned;
  for (const s of steps) if (s.event === 'configurations') here = found.whole; else if (s.event === 'try') here.push(s.sharpe);
  return found;
}

/* The same tries with their settings, for the map (P10.13): first the fixed ones of a verdict (window: null), then what each search tried. A try whose search is missing in the file is left out. */
export function settings(steps) {
  const found = []; let here = null;
  for (const s of steps) {
    if (s.event === 'train' || s.event === 'configurations') found.push(here = { window: s.window ?? null, of: s.of ?? null, tries: [] });
    else if (s.event === 'test') here = null;
    else if (s.event === 'try') here?.tries.push({ params: s.params, sharpe: s.sharpe, trades: s.trades, profit: s.profit });
  }
  return found.filter((v) => v.tries.length).sort((a, b) => (a.window !== null) - (b.window !== null));
}

/* Where each try lies on the map, from 0 to 1, in order from left to right: across goes one value, up a second one, or the Sharpe ratio if there is no second one. The axes are the ranges in the rules, so what was never tried stays empty. */
export function laid(tries, source, across, up) {
  const asked = Object.fromEntries(ranges(source).map(([name, ...ends]) => [name, ends.map(Number)])), of = (t, name) => name ? t.params['p_' + name] : t.sharpe;
  const axis = (name) => {
    const all = [...tries.map((t) => of(t, name)), ...(name ? asked[name] ?? [] : [0])], marks = ticks(Math.min(...all), Math.max(...all));
    const [low, high] = name ? [Math.min(...all), Math.max(...all)] : [marks[0], marks.at(-1)];
    return { low, high, marks: marks.filter((m) => m >= low && m <= high), place: (v) => high > low ? (v - low) / (high - low) : .5 };
  };
  const x = axis(across), y = axis(up);
  return { x, y, dots: tries.map((t) => ({ ...t, x: x.place(of(t, across)), y: y.place(of(t, up)) })).sort((a, b) => a.x - b.x || a.y - b.y) };
}

export const ratio = (v) => v.toFixed(2).replace('-', '−');
/* The sentence under the picture, and the figures beside it */
export function compared(run, { whole }) {
  if (!run.luck || !whole.length) return { text: run.answer ? 'This verdict has no luck line: its tries could not be compared.' : 'There is no luck line for this run yet: it takes a finished verdict.', numbers: [] };
  const best = Math.max(...whole), { sharpe, trials } = run.luck, steps = result(run)?.sharpe;
  const text = 'The best white dot reached ' + ratio(best) + '. Luck alone could give about ' + ratio(sharpe) + (best > sharpe ? '. Being above the line is no proof: only new days can give that.' : ', so this is no evidence of an edge.');
  return { text, numbers: [['Best try', ratio(best)], ['Luck alone, about', ratio(sharpe)], ['Tries counted by then', count(trials)], ...(steps == null ? [] : [['Step by step, as judged', ratio(steps)]])] };
}

export const left = (used, most) => most == null ? 'No limit. It has used ' + some(used, 'try', 'tries') + '.' : some(used, 'try', 'tries') + ' used, ' + (used < most ? count(most - used) + ' left.' : 'none left. Now your agent has to ask you.');

/* The largest fall of a run in percent, as a share. Runs from before P9.6 only have the one of the largest fall in USDT, which can be smaller. */
export const fell = (run) => Number.isFinite(run.honest?.worst_fall_share) ? run.honest.worst_fall_share : null;
/* Its cell in the table */
export const fall = (run) => run.honest?.fall_share == null ? '–' : fell(run) == null ? 'not known' : (fell(run) * 100).toFixed(2) + '%';

/* How many of the accounts that start in different months would have hit the limit: the row of the table that P9.6 saved, nothing is worked out again here */
function starts({ survival }, limit) {
  if (!survival) return '';
  const { starts: all, watched, tested, limits = [] } = survival, row = limits.find((r) => r.limit === limit);
  if (!all) return 'How many starting months would have hit your limit is not known: each is watched for ' + watched + ' days, and only ' + some(tested, 'day was', 'days were') + ' tested.';
  if (!row) return '';
  return 'Of ' + some(all, 'starting month', 'starting months') + ', ' + (row.hit || 'none') + ' would have hit your limit of ' + limit + '% within ' + watched + ' days.' + (row.hit ? (row.hit === 1 ? ' It took ' : ' The quickest took ') + some(row.quickest, 'day', 'days') + '.' : '');
}

/* About the human only: could they stand the largest fall of this run? Exactly at the limit counts as hit, with the same room for rounding as in honest.py. A verdict that broke off has fewer tested days, so their number is told. */
export function live(run, budget, limit) {
  const none = { share: null, over: false, starts: '' };
  if (run?.honest?.fall_share == null) return { ...none, title: 'Not known yet', text: 'It takes a finished backtest or verdict.' };
  const share = fell(run);
  if (share == null) return { ...none, title: 'Not known', text: 'Run ' + run.number + ' has no largest fall in percent: it is older than this number, or it could not be worked out.' };
  const over = share >= limit / 100 - 1e-9, usdt = (v) => count(Math.floor(v + 1e-6)), { tested } = run.honest.survival ?? {};
  const days = 'Over ' + (tested == null ? 'all tested days' : tested === 1 ? 'the one tested day' : 'all ' + count(tested) + ' tested days');
  return { title: over ? 'No. ' + days + ' it hit your limit' : 'Yes. ' + days + ' it stayed within your limit', share, over, starts: starts(run.honest, limit),
    text: 'At its worst, ' + usdt(budget) + ' USDT would have lost ' + usdt(budget * share) + ' USDT. Your limit is ' + usdt(budget * limit / 100) + ' USDT.' };
}
