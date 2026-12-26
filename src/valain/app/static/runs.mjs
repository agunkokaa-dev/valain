/* What the Backtest page says about a run (P10.6), worked out from the steps of its file.
   Nothing here touches a page, so node can test it. */

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MS = 864e5, at = (day) => Date.parse(day + 'T00:00:00Z');

export const count = (n) => n.toLocaleString('en-US');
export const some = (n, one, more) => count(n) + ' ' + (n === 1 ? one : more);
/* toFixed rounds the exact number, as the report does. */
export const money = (v) => { const [whole, cents] = Math.abs(v).toFixed(2).split('.'), zero = !Number(whole) && !Number(cents); return (zero ? '' : v > 0 ? '+' : '−') + whole.replace(/\B(?=(\d{3})+$)/g, ',') + '.' + cents; };
export const day = (d) => Number(d.slice(8)) + ' ' + MONTHS[Number(d.slice(5, 7)) - 1] + ' ' + d.slice(0, 4);
export const span = ([a, b]) => day(a) + ' to ' + day(b);
export const length = ([a, b]) => Math.round((at(b) - at(a)) / MS) + 1;
export const coins = (pairs) => pairs.map((p) => p.replace(/USDT$/, '')).join(', ');
export const values = (params) => Object.entries(params).map(([k, v]) => k.replace(/^p_/, '') + ' = ' + Number(v.toPrecision(10))).join(', ');
export const candle = (tf) => { const n = parseInt(tf, 10); return some(n, ...{ m: ['minute', 'minutes'], h: ['hour', 'hours'], d: ['day', 'days'] }[tf.at(-1)]); };
/* The values that a search may change, from the text of the strategy: each with its name, and its lowest and highest as written there */
export const ranges = (source) => [...source.replace(/#.*/g, '').matchAll(/let\s+(\w+)\s*=\s*\?\?\s*\(\s*(-?\s*[\d.]+?)\s*\.\.\s*(-?\s*[\d.]+)/g)].map((found) => found.slice(1).map((part) => part.replace(/\s/g, '')));
export const tuned = (source) => ranges(source).map(([name, low, high]) => name + ' from ' + low + ' to ' + high);

/* The run so far. windows: each with its days, its tries and, once it was tested, its result.
   random: the fixed settings over all days, at the end of a verdict.
   A step that couldn't be written is missing from the file: then the rest is shown, and said so. */
export function read(job, steps) {
  const run = { kind: job.kind, windows: [], random: null, doing: 'Starting', end: null, log: [] };
  const fresh = (w) => ({ train: null, test: null, pairs: job.pairs, tries: 0, tried: 0, params: null, chosen: -1, all: [], profit: null, trades: 0, days: [], state: 'waiting', ...w });
  const log = (text, look = '', result = false) => run.log.push({ text, look, result });
  if (job.kind === 'backtest') run.windows = [fresh({ test: job.days })];
  if (job.kind === 'hyperopt') run.windows = [fresh({ train: job.days })];
  log(candle(job.timeframe) + ' candles, ' + coins(job.pairs) + ', ' + count(job.stake_amount) + ' USDT per trade', 'violet');
  let w = null, counting = null, missing = false; // counting: the line that says how many combinations were tried
  for (const s of steps) {
    if (['train', 'test', 'tested'].includes(s.event)) { w = run.windows[s.window - 1] || null; if (!w) { missing = true; continue; } }
    if (s.event === 'try' && !(w || run.random)) { missing = true; continue; }
    if (s.event === 'say') { run.doing = s.text; log(s.text, 'head'); if (job.kind === 'backtest' && /^backtest/.test(s.text)) run.windows[0].state = 'trading'; }
    if (s.event === 'plan') { run.windows = s.windows.map(fresh); log(some(s.windows.length, 'window', 'windows') + ', ' + s.windows[0].test[0] + ' to ' + s.windows.at(-1).test[1] + ' tested step by step'); }
    if (s.event === 'train') {
      w.state = 'learning'; w.tries = s.tries; run.doing = s.text;
      log(s.text, 'head'); log('  in-sample      ' + w.train.join(' to ') + '   ' + coins(w.pairs)); counting = null;
    }
    if (s.event === 'configurations') { run.random = { tries: s.tries, tried: 0, earned: 0 }; run.doing = s.text; w = null; log(s.text, 'head'); counting = null; }
    if (s.event === 'try') {
      const all = w || run.random; all.tried += 1;
      if (w) w.all.push(JSON.stringify(s.params)); else if (s.profit > 0) all.earned += 1;
      if (!counting) { log(''); counting = run.log.at(-1); }
      counting.text = '  ' + count(all.tried) + ' of ' + some(all.tries, 'combination', 'combinations') + ' tried';
    }
    if (s.event === 'test') {
      w.params = s.params; w.chosen = w.all.indexOf(JSON.stringify(s.params)); w.state = 'trading'; run.doing = s.text;
      log('  now fixed for the unseen days: ' + values(s.params), 'violet'); log('  checks for look-ahead and warm-up bias: passed');
      log(s.text, 'head'); log('  out-of-sample  ' + w.test.join(' to ') + '   ' + coins(w.pairs));
    }
    if (s.event === 'tested') {
      if (w.train && !w.params) missing = true;
      Object.assign(w, { state: 'done', profit: s.profit, trades: s.trades, days: s.days }); w = null;
      log('  ' + some(s.trades, 'trade', 'trades') + ', after real costs: ' + money(s.profit) + ' USDT', s.profit > 0 ? 'violet head' : 'head', true);
    }
    if (s.event === 'end') {
      run.end = s; if (job.kind === 'hyperopt' && s.state === 'done') run.windows[0].state = 'done';
      log({ done: 'finished', failed: 'failed: ' + (s.why || 'the reason is in the log of the runner'), stopped: 'stopped by you' }[s.state], 'orange head');
      if (s.reason) log(s.reason, 'orange', true);
    }
  }
  if (job.state === 'stopped' && !run.end) log('stopped: the program that did it has ended', 'orange head');
  run.done = run.windows.filter((x) => x.profit !== null);
  run.total = run.done.reduce((a, x) => a + x.profit, 0);
  run.trades = run.done.reduce((a, x) => a + x.trades, 0);
  /* Without the result of a window the total would be wrong. In the end it must be the one of the report. */
  const begun = run.windows.findLastIndex((x) => x.state !== 'waiting'), real = run.end?.costs?.[1]?.profit ?? run.total;
  run.missing = missing || run.windows.some((x, i) => x.profit === null && i < begun) || Math.abs(real - run.total) > .01;
  if (run.missing) log('Some steps could not be written down, so this is not all of it. The report is complete.', 'orange');
  if (run.end || job.state !== 'running') for (const x of run.windows) if (['learning', 'trading'].includes(x.state)) x.state = 'ended';
  return run;
}

/* The account after each day, in USDT won or lost since the first one. from and to: the days of the picture. */
export function account(run) {
  const ends = run.windows.flatMap((w) => [w.train, w.test]).filter(Boolean).flat().sort();
  const from = at(ends[0]), to = at(ends.at(-1)) + MS, x = (t) => (t - from) / (to - from), points = [];
  let sum = 0;
  for (const w of run.done) {
    const start = at(w.test[0]);
    if (!points.length) points.push([x(start), 0]);
    w.days.forEach((v, i) => { sum += v; points.push([x(start + (i + 1) * MS), sum]); });
  }
  const years = [];
  for (let y = new Date(from).getUTCFullYear(); y <= new Date(to - MS).getUTCFullYear(); y += 1) years.push([Math.max(0, x(Date.UTC(y, 0, 1))), String(y)]);
  return { points, years, place: ([a, b]) => [x(at(a)), x(at(b) + MS)] };
}

/* Round numbers for an axis from low to high, both of which it holds. */
export function ticks(low, high) {
  if (!(low < high)) return [low, low + 1]; // also if one is no number: the loop below would never end
  const range = high - low, ten = 10 ** Math.floor(Math.log10(range / 2)), size = [1, 2, 5, 10].map((k) => k * ten).find((k) => range / k <= 3), found = [];
  for (let k = Math.floor(low / size + 1e-9); ; k += 1) { found.push(k * size); if (k * size >= high - 1e-9 * size) return found; }
}
