/* The Backtest page (P10.6): the run that goes on now, and the ended ones step by step.
   It can ask a run to stop. It can't start one. */
import { account, candle, coins, count, length, money, read, some, span, ticks, tuned, values } from '/static/runs.mjs';

const $ = (id) => document.getElementById(id);
const make = (tag, cls, ...inside) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...inside); return e; };
const show = (id, on) => { $(id).hidden = !on; };
const say = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };
const pc = (v) => (v * 100).toFixed(2) + '%', SPEEDS = { 1: 3, 3: 8, 8: 1 }, STATES = { running: 'running', done: 'finished', failed: 'failed', stopped: 'stopped' };

let list = [], job = null, steps = [], view = 'live', step = 0, place = 0, speed = 1, timer = null, sure = false, drawn = '';

const wanted = () => Number(/^#\d{1,9}$/.test(location.hash) && location.hash.slice(1)) || list[0]?.number;
const pin = () => history.replaceState(null, '', '#' + job.number); // whoever looks at a run keeps it when a new one begins
const kind = (j) => j.exam ? 'Exam ' + j.exam : { backtest: 'Backtest', hyperopt: 'Search for values', verdict: 'Verdict' }[j.kind] + ' of ' + j.strategy;
const pause = () => { clearInterval(timer); timer = null; };
const ago = (t) => { const m = Math.max(0, Math.floor((Date.now() - new Date(t)) / 6e4)); return m < 60 ? some(m, 'minute', 'minutes') : some(Math.floor(m / 60), 'hour', 'hours') + ' and ' + some(m % 60, 'minute', 'minutes'); };
const clock = (t) => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) + ', ' + new Date(t).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });

async function ask(url, how) {
  try { return await (await fetch(url, how)).json(); } catch { return { error: 'The Valain app doesn’t answer. Is its window still open?' }; }
}

/* ---------- parts of the page ---------- */

function squares(run, hidden) {
  $('steps').replaceChildren(...run.windows.map((w, i) => {
    const now = ['learning', 'trading'].includes(w.state), done = w.state === 'done';
    const what = done ? hidden ? 'done' : w.profit > 0 ? 'won' : w.profit < 0 ? 'lost' : 'even' : now ? 'now' : 'waiting';
    return make('li', what, String(i + 1), make('span', 'unseen', ', ' + { done: 'done', won: 'made money', lost: 'lost money', even: 'no gain or loss', now: 'under way', waiting: w.state === 'ended' ? 'not finished' : 'not started' }[what]));
  }));
}

function cards(run, hidden) {
  const w = run.windows.findLast((x) => x.state !== 'waiting') || run.windows[0], names = tuned(job.source);
  show('learn', w.train); show('prove', w.test);
  if (w.train) {
    $('learn').classList.toggle('active', w.state === 'learning');
    say('learning', { waiting: 'Waiting', learning: 'Learning', ended: w.params ? 'Done' : 'Ended' }[w.state] || 'Done');
    say('trained', span(w.train) + ', on ' + coins(w.pairs));
    say('ask', names.length ? 'Tries ' + names.join(' and ') + '.' : 'Nothing to tune.');
    $('cells').replaceChildren(...Array.from({ length: w.tries }, (_, i) => make('i', i === w.chosen ? 'best' : i < w.tried ? 'on' : '')));
    say('tried', count(w.tried) + ' of ' + some(w.tries, 'combination', 'combinations') + ' tried');
    $('cells').setAttribute('aria-label', $('tried').textContent);
    say('got', w.params ? 'Goes into the test: ' + values(w.params) : run.kind === 'hyperopt' && w.state === 'done' ? 'The best of many always looks good on the days it was picked on.' : '');
  }
  if (w.test) {
    const alone = !w.train;
    $('prove').classList.toggle('active', w.state === 'trading');
    say('proof', alone ? 'One backtest' : 'Out-of-sample: prove it');
    say('trading', { waiting: 'Waiting', learning: 'Waiting', trading: 'Trading', ended: 'Ended', done: 'Done' }[w.state]);
    say('tested', span(w.test) + ', on ' + coins(w.pairs) + ' (' + some(length(w.test), 'day', 'days') + ')');
    say('fixed', alone ? 'With the default values. These days are known, so a good result proves nothing.' : w.params ? 'Now fixed: ' + values(w.params) + '.' : w.state === 'ended' ? 'It never got its values.' : w.state === 'done' ? 'Its values could not be written down.' : 'Waits for the values. Nothing changes after that.');
    say('result', w.profit === null ? w.state === 'trading' ? alone ? 'Trading' : 'Trading unseen days' : w.state === 'ended' ? 'Not finished' : 'Not started' : hidden ? 'Hidden until the end' : money(w.profit) + ' USDT');
    $('result').classList.toggle('violet', w.profit > 0 && !hidden);
    const n = run.done.length;
    say('sofar', (w.profit === null ? '' : some(w.trades, 'trade', 'trades') + '. ') + (alone ? '' : run.missing ? 'Some steps are missing, so there is no total' : !n ? 'No finished step yet' : hidden ? n + ' of ' + some(run.windows.length, 'step', 'steps') + ' finished' : 'Total after ' + some(n, 'step', 'steps') + ': ' + money(run.total) + ' USDT'));
  }
}

const label = (text, where, cls = '') => { const s = make('span', cls, text); Object.assign(s.style, where); return s; };
const scale = (all) => { const marks = ticks(Math.min(0, ...all), Math.max(0, ...all)), low = marks[0], high = marks.at(-1); return { marks, y: (v) => (high - v) / (high - low) }; };
const axis = ({ marks, y }) => marks.flatMap((m) => { const line = make('i', m ? 'rule' : 'rule zero'); line.style.top = pc(y(m)); return [line, label(money(m).replace('.00', ''), { top: pc(y(m)) }, 'mark')]; });

function picture(run, chosen) {
  const a = account(run), n = run.windows.length, [left, right] = a.place(run.windows[chosen].test);
  show('bystep', view === 'steps' && n > 1); show('chosen', view === 'steps' && n > 1);
  if (!$('bystep').hidden) {
    const [from, to] = a.place(run.windows[chosen].train), [tuning, unseen] = $('when').children;
    Object.assign(tuning.style, { left: pc(from), width: pc(to - from) }); Object.assign(unseen.style, { left: pc(left), width: pc(right - left) });
    const s = scale(run.done.map((w) => w.profit)), old = document.activeElement?.closest?.('#bars') ? chosen : -1;
    $('bars').replaceChildren(...axis(s), ...run.done.map((w, i) => {
      const [x, end] = a.place(w.test), b = make('button', w.profit > 0 ? 'won' : 'lost', make('i')); b.type = 'button';
      Object.assign(b.style, { left: pc(x), width: pc(end - x) }); b.setAttribute('aria-pressed', String(i === chosen)); b.title = 'Step ' + (i + 1) + ', ' + money(w.profit) + ' USDT'; b.setAttribute('aria-label', b.title);
      if (i <= chosen) Object.assign(b.firstChild.style, { top: pc(Math.min(s.y(w.profit), s.y(0))), height: pc(Math.abs(s.y(w.profit) - s.y(0))) });
      b.onclick = () => { pause(); pin(); step = i; draw(); };
      return b;
    }));
    if (old >= 0) $('bars').querySelectorAll('button')[old]?.focus();
  }
  const s = scale(a.points.map(([, v]) => v)), part = view === 'steps' ? a.points.filter(([x]) => x <= right + 1e-9) : a.points, last = part.at(-1);
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), path = document.createElementNS(svg.namespaceURI, 'path'), dot = make('b');
  svg.setAttribute('viewBox', '0 0 1000 1000'); svg.setAttribute('preserveAspectRatio', 'none'); svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', last ? 'The account, now ' + money(last[1]) + ' USDT' : 'No tested day yet');
  path.setAttribute('d', part.map(([x, v], i) => (i ? 'L' : 'M') + (x * 1000).toFixed(1) + ' ' + (s.y(v) * 1000).toFixed(1)).join('')); svg.append(path);
  if (last) Object.assign(dot.style, { left: pc(last[0]), top: pc(s.y(last[1])) });
  $('account').replaceChildren(...axis(s), svg, ...(last ? [dot] : []));
  $('years').replaceChildren(...a.years.filter(([x], i, all) => i === all.length - 1 || all[i + 1][0] - x > .08).map(([x, y]) => label(y, { left: pc(x) })));
}

function aside(run, chosen) {
  const w = run.windows[chosen], sofar = run.done.slice(0, chosen + 1), sum = sofar.reduce((a, x) => a + x.profit, 0);
  say('which-step', 'Step ' + (chosen + 1) + ' of ' + run.windows.length);
  say('tune', w.train ? span(w.train) + '. It chose ' + values(w.params) + '.' : '');
  say('trade', span(w.test) + ', on ' + coins(w.pairs) + '. ' + some(w.trades, 'trade', 'trades') + '.');
  say('earned', money(w.profit) + ' USDT'); $('earned').classList.toggle('violet', w.profit > 0);
  say('total', money(sum) + ' USDT'); say('score', sofar.filter((x) => x.profit > 0).length + ' of ' + some(chosen + 1, 'step', 'steps') + ' made money');
}

function facts(run) {
  const days = run.done.map((w) => w.test), names = tuned(job.source);
  const all = { Coins: coins(job.pairs), Candles: candle(job.timeframe), 'Tested days': span([days[0][0], days.at(-1)[1]]), Money: count(job.wallet) + ' USDT, ' + count(job.stake_amount) + ' per trade, at most ' + job.max_open_trades + ' open',
    [run.kind === 'backtest' ? 'Values' : 'Tuned values']: run.kind === 'backtest' ? 'the default ones' : names.join(', '), Trades: count(run.trades), Idea: job.idea ? 'number ' + job.idea : 'none named' };
  $('facts').replaceChildren(make('dl', '', ...Object.entries(all).map(([k, v]) => make('div', '', make('dt', '', k), make('dd', '', v)))));
}

function terminal(run, hidden) {
  const box = $('log'), below = box.scrollHeight - box.scrollTop - box.clientHeight < 30 || !box.childElementCount;
  box.replaceChildren(...run.log.map((l) => make('div', l.result && hidden ? 'head' : l.look, l.result && hidden ? '  the result is hidden until the end' : l.text)));
  if (below) box.scrollTop = box.scrollHeight;
}

/* ---------- the page ---------- */

function draw() {
  show('lead', job); show('none', !list.length);
  for (const id of ['exam', 'squares', 'cards', 'facts', 'picture', 'why', 'ends', 'answer', 'again', 'terminal', 'made', 'playing', 'stopping', 'sure']) if (!job || id !== 'sure') show(id, false);
  if (!job) return;
  const going = job.state === 'running';
  show('stopping', going); show('sure', going && sure); $('stop').disabled = job.stopping; say('stop', job.stopping ? 'Stopping…' : 'Stop this run');
  say('cost', 'What it tried so far stays in the record and counts, and it can’t go on later.' + (job.exam ? ' The exam counts as taken.' : ''));
  if (job.exam) {
    say('title', 'Exam ' + job.exam); say('about', ''); show('exam', true);
    say('window', (job.window ? 'Window ' + job.window + ' of ' + job.of : 'Starting') + (going ? '' : ', ' + STATES[job.state])); say('now', '');
    return;
  }
  const whole = read(job, steps), ready = !going && whole.end?.state === 'done' && whole.done.length > 0 && !whole.missing;
  if (view === 'steps' && !ready) view = 'live';
  const run = view === 'replay' ? read(place < steps.length ? { ...job, state: 'running' } : job, steps.slice(0, place)) : whole;
  const over = !going && (view !== 'replay' || place === steps.length), hidden = $('hide').checked && !over;
  show('made', job.made_up);
  say('title', (going ? 'Live: ' : '') + kind(job));
  say('about', going ? 'It goes on if you close this page or Claude Code.' : view === 'replay' ? 'A fast replay of the run of ' + clock(job.time) + '.' : (job.made_up ? 'On made-up data, ' : 'On practice days, ') + clock(job.time) + '.');
  say('now', !over || view === 'live' ? (going ? 'Running for ' + ago(job.time) + ': ' : '') + (over ? { done: 'Finished.' + (run.missing ? ' Some steps could not be written down. The report is complete.' : ''), failed: 'It failed. All its tries stay in the record and count.', stopped: 'It was stopped. All its tries stay in the record and count.' }[job.state] : run.doing + (run.random ? ', ' + run.random.tried + ' of ' + run.random.tries : '')) : run.kind === 'backtest' ? 'One setting over days that are known. A good result here proves nothing.' : '');
  const any = run.windows.length > 0, live = view !== 'steps';
  if (run.windows.length > 1 && live) { squares(run, hidden); show('squares', true); }
  if (any && live) { cards(run, hidden); show('cards', true); }
  if (run.done.length && !hidden && !run.missing) { picture(run, step); show('picture', true); }
  if (live) { show('terminal', true); terminal(run, hidden); }
  else {
    facts(run); show('facts', true); aside(run, step); show('why', run.random);
    if (run.random) { say('fixedones', run.random.earned + ' of ' + run.random.tried + ' earned'); say('honest', money(run.total) + ' USDT'); }
  }
  if (!live || (over && run.missing && run.end?.state === 'done')) { // these come from the report, not from the steps
    show('ends', run.end.costs);
    $('costs').replaceChildren(...(run.end.costs || []).map((c) => { const th = make('th', '', c.name); th.scope = 'row'; return make('tr', '', th, make('td', '', money(c.profit))); }));
    show('answer', run.end.answer); say('said', run.end.answer || ''); say('reason', run.end.reason || '');
  }
  const many = view === 'steps' ? run.done.length > 1 : view === 'replay';
  show('playing', many); show('speed', view === 'replay'); say('play', timer ? 'Pause' : 'Play'); say('speed', speed + 'x'); $('speed').setAttribute('aria-label', 'Speed: ' + speed + ' times');
  $('slider').min = view === 'replay' ? 0 : 1; $('slider').max = view === 'replay' ? steps.length : run.done.length; $('slider').value = view === 'replay' ? place : step + 1;
  $('slider').setAttribute('aria-label', view === 'replay' ? 'Position in the run' : 'Step');
  show('again', !going && steps.length > 1); say('watch', view === 'replay' ? 'Back to the result' : 'Watch it run again');
}

function open(j) {
  const fresh = job?.number !== j.number || job.time !== j.time, was = job?.state;
  if (fresh) { pause(); steps = []; view = 'live'; sure = false; drawn = ''; }
  steps.push(...j.steps); job = j; if (j.state !== 'running' || j.stopping) wrong = '';
  if (j.state !== 'running' && (fresh || was === 'running')) { view = 'steps'; step = job.exam ? 0 : Math.max(0, read(job, steps).done.length - 1); sure = false; }
  const now = [j.number, j.state, j.stopping, j.window, steps.length, j.state === 'running' && ago(j.time || Date.now())].join();
  if (now !== drawn) { drawn = now; draw(); }
}

let round = 0, busy = false, wrong = ''; // wrong: why it couldn't be stopped
const trouble = (text = '') => say('problem', wrong || text);
async function look() {
  if (busy) return;
  busy = true;
  try {
    if (round % 5 === 0) {
      const j = await ask('/api/jobs'); trouble(j.error);
      if (j.jobs) {
        list = j.jobs; show('choose', list.length); const now = wanted(), known = list.some((x) => x.number === now) ? list : [...list, { number: now, older: true }];
        const text = JSON.stringify([known, now]);
        if ($('which').dataset.shown !== text) { $('which').dataset.shown = text; $('which').replaceChildren(...known.filter((x) => x.number).map((x) => { const o = make('option', '', x.number + '. ' + (x.error ? 'can’t be read' : x.older ? 'older' : kind(x) + ', ' + STATES[x.state])); o.value = x.number; o.selected = x.number === now; return o; })); }
      }
    }
    round += 1;
    const n = wanted();
    if (!n) { job = null; draw(); return; }
    if (job?.number === n && job.state !== 'running' && drawn) return;
    const j = await ask('/api/jobs/' + n + '?after=' + (job?.number === n ? steps.length : 0));
    if (n !== wanted()) return;
    if (j.error) { trouble(j.error); if (job?.number !== n) { job = null; draw(); } } else { if (job?.number === n && job.time !== j.time) { job = null; return; } trouble(); open(j); }
  } finally { busy = false; }
}

function play(from) {
  const end = last();
  const go = (n) => { if (view === 'replay') place = n; else step = n; };
  pause(); pin(); go(from);
  timer = setInterval(() => { const n = Math.min(end, (view === 'replay' ? place : step) + (view === 'replay' ? speed : 1)); go(n); if (n >= end) pause(); draw(); }, view === 'replay' ? 100 : 1100);
  draw();
}
const here = () => view === 'replay' ? place : step, last = () => view === 'replay' ? steps.length : read(job, steps).done.length - 1;
$('play').onclick = () => { if (timer) { pause(); draw(); } else play(here() >= last() ? 0 : here()); };
$('restart').onclick = () => play(0);
$('speed').onclick = () => { speed = SPEEDS[speed]; draw(); };
$('slider').oninput = (e) => { pause(); pin(); if (view === 'replay') place = Number(e.target.value); else step = Number(e.target.value) - 1; draw(); };
$('watch').onclick = () => { pause(); if (view === 'replay') { view = 'steps'; draw(); } else { view = 'replay'; play(0); } };
$('hide').onchange = draw;
$('which').onchange = (e) => { location.hash = e.target.value; };
addEventListener('hashchange', () => { round = 0; wrong = ''; look(); });
$('stop').onclick = () => { sure = true; wrong = ''; trouble(); draw(); $('no').focus(); };
$('no').onclick = () => { sure = false; draw(); $('stop').focus(); };
$('yes').onclick = async () => {
  sure = false; const j = await ask('/api/jobs/' + job.number + '/stop', { method: 'POST' });
  if (j.error) { wrong = j.error; trouble(); } else job.stopping = j.stopping;
  draw(); $('now').focus();
};
look(); setInterval(look, 1000);
