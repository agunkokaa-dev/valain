/* What the Research page says about the runs of an idea (P10.7). Nothing here touches a page, so
   node can test it. Nothing here ranks runs: the best try is told only beside the luck line. */
import { count, money, random, ranges, some, ticks, values } from './runs.mjs';

export const REAL = 'After real costs';
export const result = (r) => r.costs?.find((c) => c.name === REAL);

/* The rules, each as one line, without comments and without the name. A line goes on in the next one while a parenthesis is open (dsl.md). */
function rules(source) {
  const out = []; let open = 0;
  for (const l of source.split('\n').map((v) => v.replace(/#.*/, '').replace(/\s+/g, ' ').trim()).filter(Boolean)) { out.push(open > 0 ? out.pop() + ' ' + l : l); open += l.split('(').length - l.split(')').length; }
  return out.filter((l) => !/^(dsl|strategy) /.test(l));
}

/* What can be chosen (P10.20): the saved ideas, newest first; then each strategy whose runs name none of them, the one with the newest run first; the random rules as one, at the end. Each run is in exactly one. */
export function entries({ ideas, runs }) {
  const found = new Map([...ideas].reverse().map((idea) => [String(idea.number), { key: String(idea.number), idea, runs: [] }])), last = { key: 'random-rules', name: 'Random rules (P7.12)', idea: null, runs: [] }; // no strategy can have a name with a hyphen, or only of digits
  for (const r of runs) {
    if (found.get(String(r.idea))?.idea) found.get(String(r.idea)).runs.push(r); else if (random(r)) last.runs.push(r);
    else { if (!found.has(r.strategy)) found.set(r.strategy, { key: r.strategy, name: r.strategy, idea: null, runs: [] }); found.get(r.strategy).runs.push(r); }
  }
  return [...found.values(), ...(last.runs.length ? [last] : [])];
}

/* Whether the tries of a run can be turned in 3D (P10.23): one tuned value, window by window, or two against each other. A backtest tries one setting only. */
export const solid = (r) => { const n = r.state === 'done' ? ranges(r.source).length : 0; return n === 1 ? r.kind === 'verdict' : n === 2 && r.kind !== 'backtest'; };

const part = (l) => l.match(/^(let \w+|exit \w+|\w*)/)[0]; // which rule a line is, whatever it says
/* The rules of a version, line by line, each in pieces of [kind, text]: 'ins' is new, 'del' was there before, '' is the same */
export function marked(old, now) {
  const before = rules(old), after = rules(now), gone = before.filter((l) => !after.includes(l));
  const lines = after.map((l) => {
    if (before.includes(l)) return [['', l]];
    const i = gone.findIndex((g) => part(g) === part(l)); if (i < 0) return [['ins', l]];
    const a = gone.splice(i, 1)[0].split(' '), b = l.split(' '), few = Math.min(a.length, b.length); let s = 0, e = 0;
    while (s < few && a[s] === b[s]) s += 1; while (e < few - s && a.at(-1 - e) === b.at(-1 - e)) e += 1;
    return [['', b.slice(0, s)], ['del', a.slice(s, a.length - e)], ['ins', b.slice(s, b.length - e)], ['', b.slice(b.length - e)]].filter(([, words]) => words.length).map(([kind, words]) => [kind, words.join(' ')]);
  });
  return [...lines, ...gone.map((l) => [['del', l]])];
}

/* What is new against the run before it. runs: of one idea, newest first. */
export function changed(runs, i) {
  const now = runs[i], old = runs[i + 1];
  if (!old) return 'First version';
  // of two versions of one rule only the new one is told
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

/* The same tries with their settings, for the map (P10.13). maps: first the fixed ones of a verdict (window: null), then what each search tried.
   out: how many are left out, because a step or a number is missing in the file: a step that couldn't be written isn't there. */
export function settings(steps) {
  const maps = [], many = Math.max(1, ...steps.map((s) => Object.keys(s.params ?? {}).length)); let here = null, out = 0;
  for (const s of steps) {
    if (s.event === 'train' || s.event === 'configurations') maps.push(here = { window: s.window ?? null, of: s.of ?? null, tries: [] });
    else if (s.event === 'test' || s.event === 'tested') here = null;
    else if (s.event === 'try') {
      const { params, sharpe, trades, profit } = s, own = Object.values(params ?? {});
      if (here && own.length === many && [...own, sharpe, trades, profit].every(Number.isFinite)) here.tries.push({ params, sharpe, trades, profit }); else out += 1;
    }
  }
  return { maps: maps.filter((v) => v.tries.length).sort((a, b) => (a.window !== null) - (b.window !== null)), out };
}

/* Where each try lies on the map, in order from left to right: x from 0 at the left to 1, y from 0 at the top to 1. Across goes one value, up a second one, or the Sharpe ratio if there is no second one. The axes are the ranges in the rules, so what was never tried stays empty.
   With three values or more, several tries can have the same place. Then they are set side by side: `same` of them, each `beside` its place by so many pixels.
   look and much: which side of 0 it is on, and how far from it, 1 for the farthest one here. */
export function laid(tries, source, across, up) {
  const asked = Object.fromEntries(ranges(source).map(([name, ...ends]) => [name, ends.map(Number)])), of = (t, name) => name ? t.params['p_' + name] : t.sharpe;
  const axis = (name, place) => {
    const all = [...tries.map((t) => of(t, name)), ...(name ? asked[name] ?? [] : [0])], marks = ticks(Math.min(...all), Math.max(...all));
    const [low, high] = name ? [Math.min(...all), Math.max(...all)] : [marks[0], marks.at(-1)];
    const at = (v) => place(high > low ? (v - low) / (high - low) : .5), room = 1e-9 * (high - low); // 0.1 + 2 * 0.1 is a little more than 0.3
    return { low, high, at, marks: marks.filter((m) => m >= low - room && m <= high + room).map((m) => ({ value: m, at: at(m) })) };
  };
  const x = axis(across, (v) => v), y = axis(up, (v) => 1 - v), most = Math.max(...tries.map((t) => Math.abs(t.sharpe))) || 1;
  const dots = tries.map((t) => ({ ...t, x: x.at(of(t, across)), y: y.at(of(t, up)), look: t.sharpe > 0 ? 'plus' : 'minus', much: Math.abs(t.sharpe) / most })).sort((a, b) => a.x - b.x || b.y - a.y);
  for (let i = 0, same; i < dots.length; i += same) {
    same = dots.slice(i).filter((d) => d.x === dots[i].x && d.y === dots[i].y).length;
    for (let k = 0; k < same; k += 1) Object.assign(dots[i + k], { same, beside: same < 2 ? 0 : (k - (same - 1) / 2) * Math.min(10, 30 / (same - 1)) });
  }
  return { x, y, most, dots };
}

/* The settings nearest to one of them (P10.20), as places in the list, nearest first. How far: the distance between the values, each divided by its range in the rules, so that a wide range doesn't outweigh a narrow one. Of two that are as near, the one with the lower values, so that the answer doesn't hang on how the map is shown. */
export function nearest(tries, i, source, most = 6) {
  const wide = Object.fromEntries(ranges(source).map(([name, low, high]) => ['p_' + name, Math.abs(high - low) || 1])), me = tries[i].params;
  const far = (t) => Math.round(1e9 * Math.hypot(...Object.keys(me).map((k) => (t.params[k] - me[k]) / (wide[k] ?? 1)))), lower = (a, b) => Object.keys(me).map((k) => tries[a].params[k] - tries[b].params[k]).find((v) => v) ?? 0;
  return tries.map((t, k) => [k, far(t)]).filter(([k]) => k !== i).sort((a, b) => a[1] - b[1] || lower(a[0], b[0])).slice(0, most).map(([k]) => k);
}
export function neighbours(tries, near) {
  const good = near.filter((k) => tries[k].profit > 0).length; if (!near.length) return 'There is no other setting to compare it with.';
  return near.length === 1 ? 'The only other setting ' + (good ? 'earned' : 'didn’t earn') + ' money.' : 'Of its ' + near.length + ' nearest settings, ' + (good || 'none') + ' earned money.';
}
/* All tries in a row by Sharpe ratio: how far right each lies (0 to 1), and how many lie under it there. luck: the line of a verdict, only for its fixed settings */
export function heaped(tries, luck, columns = 70) {
  const all = [0, ...tries.map((t) => t.sharpe), ...(luck == null ? [] : [luck])], marks = ticks(Math.min(...all), Math.max(...all)), wide = marks.at(-1) - marks[0], x = (v) => (v - marks[0]) / wide, heap = {};
  const spots = tries.map((t) => { const at = x(t.sharpe), c = Math.min(columns - 1, Math.floor(at * columns)); heap[c] = (heap[c] ?? 0) + 1; return { x: at, under: heap[c] - 1 }; });
  return { marks: marks.map((value) => ({ value, at: x(value) })), spots, high: Math.max(...Object.values(heap)), luck: luck == null ? null : x(luck) };
}
/* Window by window: each try of its search at its value of one name, the value it chose, and what the unseen days after it brought. run: of read() in runs.mjs */
export function rows(run, maps, name, source) {
  const list = run.windows.map((w, i) => ({ window: i + 1, test: w.test, tries: maps.find((m) => m.window === i + 1)?.tries ?? [], chosen: w.params?.['p_' + name] ?? null, profit: w.profit })).filter((r) => r.tries.length || r.chosen !== null);
  const all = list.flatMap((r) => [...r.tries.map((t) => t.params['p_' + name]), ...(r.chosen === null ? [] : [r.chosen])]), asked = ranges(source).find(([n]) => n === name)?.slice(1).map(Number) ?? [], low = Math.min(...asked, ...all), high = Math.max(...asked, ...all);
  return { list, low, high, x: (v) => high > low ? (v - low) / (high - low) : .5 };
}
export function moved({ list, low, high }, name) {
  const all = list.map((r) => r.chosen).filter((v) => v !== null); if (!all.length) return 'No value is chosen yet.';
  const [a, b] = [Math.min(...all), Math.max(...all)]; return (a === b ? 'Every window chose ' + name + ' = ' + exact(a) : 'The chosen ' + name + ' lay between ' + exact(a) + ' and ' + exact(b)) + ', in a range from ' + exact(low) + ' to ' + exact(high) + '.';
}
/* What a run would add to the tries, as shares of the bar. most: the ceiling, null if there is none, and then there is no bar */
export function added(used, most, more) {
  const past = most != null && used + more > most, share = (v) => most ? Math.min(1, v / most) : 1;
  return { used: share(used), more: share(used + more) - share(used), past,
    text: 'Then ' + count(used + more) + (most == null ? ' would be used. You set no ceiling.' : ' of your ' + count(most) + ' would be used.' + (past ? ' That is past your ceiling, so it would be refused.' : '')) };
}

/* The words of the map. title and lost also without a single try. */
export const title = (run, maps) => 'Settings map' + (maps.length ? ' of run ' + run.number : '');
export const without = (run, out) => out ? some(out, 'try', 'tries') + ' of run ' + run.number + (out === 1 ? ' isn’t' : ' aren’t') + ' on this map: in its file a step or a number is missing.' : '';
export const about = (run, fixed) => fixed
  ? 'These were drawn at random and cover all the tested days, so this is the fair picture. They are the white dots above' + (run.luck ? ', and the luck line belongs to them.' : '.')
  : 'A search made these tries, on the days it was tuned on. After its first 30 tries it goes where results were good, so many dots in one place don’t mean that the place is good.';
export const ends = (name, { low, high }) => name + ', from ' + exact(low) + ' to ' + exact(high);
export const exact = (v) => String(Number(v.toPrecision(10))).replace('-', '−');
export const nth = (dots, i) => (i + 1) + ' of ' + dots.length + ', from left to right' + (dots[i].same > 1 ? '. ' + dots[i].same + ' tries have this place, so they are set side by side.' : '');
export const read = (d) => values(d.params) + ': Sharpe ratio ' + ratio(d.sharpe) + ', ' + some(d.trades, 'trade', 'trades') + ', ' + money(d.profit) + ' USDT';

/* Runs that can't be told: nobody knows whose they were. numbers: newest first. */
export function gone(numbers) {
  if (!numbers.length) return '';
  const one = numbers.length === 1, more = numbers.length - 5, names = numbers.slice(0, 5), last = more > 0 ? some(more, 'other', 'others') : names.pop();
  return (one ? 'Run ' : 'Runs ') + (names.length ? names.join(', ') + ' and ' : '') + last + (one ? ' isn’t shown: its file is gone or can’t be read. It' : ' aren’t shown: their files are gone or can’t be read. They') + ' may belong here.';
}
/* For an idea without a run to show. What it used is in the registry, with or without a file. */
export function nothing(idea) {
  const used = [idea?.tries && some(idea.tries, 'try', 'tries') + (idea.exams ? ' (those of exams too)' : ''), idea?.made_up && some(idea.made_up, 'try', 'tries') + ' on made-up data'].filter(Boolean);
  if (!used.length) return 'No run yet. Your agent starts them.';
  return 'There is no practice run to show, but the record keeps ' + used.join(' and ') + '. ' + (idea.exams ? 'Exams aren’t shown here, and the files of any other runs are gone or can’t be read.' : 'The files of those runs are gone or can’t be read.');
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
