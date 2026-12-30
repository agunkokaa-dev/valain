/* The page "Work on an idea" (P10.26): read the rules, press Run, watch it, read the answer.
   It sends no rules, only where they are and the fingerprint of what it showed, and the gate checks everything again.
   The plain words come from the app, which writes them from the rules themselves (dsl/words.py). */
import { account, date, lanes, move, placed, totals, within } from '/static/account.mjs';
import { move as moved, rise, rolled, still } from '/static/motion.mjs';
import { $, ask, bars, clock, ended, figures, fill, lines, make, pc, picture, say, show } from '/static/page.mjs';
import { chat, write } from '/static/chat.mjs';
import { coins, count, day, money, random, read } from '/static/runs.mjs';
import { about, asked, common, first, lines as told_, newer, own, place, rows, stages, tries, twin, when, wrong } from '/static/work.mjs';
import { short } from '/static/words.mjs';

const ASK = 'The Valain app doesn’t answer. Look at Backtest before you press Run again: the run may have started.', NAMES = ['rules', 'watch', 'answer'];
let told = null, shown = null, choice = null, starting = false; // told: what can be chosen. shown: the rules on the page. choice: what the run takes
let job = null, steps = [], saved = null, now = null, sure = false; // the run that is watched. now: what its pictures are made of
let known = 0; // the last draft that was there when these rules were opened
let step = 'rules', at = 0, speed = 1, film = null, turn = 0; // at: the day that is shown, counted from the first. film: the timer while it plays. turn: an answer that comes too late is dropped

const snapshot = () => told.snapshots.find((s) => s.name === choice?.snapshot) ?? null, number = (id) => $(id).value === '' ? NaN : Number($(id).value), going = () => job?.state === 'running';
const option = (value, text, on) => { const o = make('option', '', text); o.value = value; o.selected = on; return o; };
/* A browser says nothing if the address stays as it is, so then the page has to be opened again from here */
const visit = (hash) => { if (location.hash === hash) again(); else location.hash = hash; };
const link = (href, text) => { const a = make('a', '', text); a.href = href; if (href[0] === '#') a.onclick = (e) => { e.preventDefault(); visit(href); }; return a; };

function go(to, focus = true) {
  step = to; if (to !== 'watch') pause();
  for (const name of NAMES) { show(name, name === to); $('to-' + name).setAttribute('aria-pressed', String(name === to)); }
  $('to-watch').disabled = !job; $('to-answer').disabled = !job || going() || !now?.run.end?.costs;
  if (focus) $({ rules: 'rules-name', watch: 'watch-name', answer: 'word' }[to]).focus();
}

/* ---------- 1 the rules, and what the run takes ---------- */
function menu() {
  const on = shown ? shown.place + '-' + shown.name : '', runs = told.jobs.filter((j) => !j.error && !j.exam && !random(j));
  const list = [['Drafts of your agent', told.drafts.map((d) => ['draft-' + d.number, d.number + '. ' + d.strategy + (d.idea ? ', idea ' + d.idea : ''), on === 'draft-' + d.number])], ['Examples', told.examples.map((name) => ['example-' + name, name, on === 'example-' + name])], ['Earlier runs', runs.map((j) => ['run-' + j.number, j.number + '. ' + j.strategy + (j.idea ? ', idea ' + j.idea : '') + (j.made_up ? ', made-up data' : ''), on === 'run-' + j.number])]].filter(([, all]) => all.length);
  fill($('which'), [...(on ? [] : [['', [['', 'Choose…', true]]]]), ...list], ([name, all]) => { if (!name) return option('', 'Choose…', true); const g = make('optgroup', '', ...all.map((o) => option(...o))); g.label = name; return g; });
}
function chosen(settings) {
  const s = told.snapshots.find((x) => x.name === settings?.snapshot), free = (x) => x.coins.filter((c) => !c.why).map((c) => c.pair);
  if (s && settings.days && settings.pairs.every((p) => free(s).includes(p))) return { ...settings, idea: null };
  const other = s ?? told.snapshots[0] ?? null; return { snapshot: other?.name ?? '', ...first(other), ...told.money, idea: null };
}
async function open(where) {
  const mine = turn += 1, idea = where.place === 'idea' ? Number(where.name) : null, from = idea ? own(told, idea) : where; say('refused', '');
  const found = from && await ask('/api/rules/' + from.place + '/' + from.name); if (mine !== turn) return; known = told.drafts[0]?.number ?? 0;
  shown = found && !found.lost && found.source !== undefined ? found : null; say('problem', found?.error && !shown ? found.error : '');
  if (!choice || shown?.settings) choice = chosen(shown?.settings); choice.idea = shown?.idea ?? idea ?? (choice.idea && told.ideas.some((i) => i.number === choice.idea) ? choice.idea : null);
  rules(); go('rules', false); chat(choice?.idea ?? 0);
}
function rules() {
  menu(); if (!shown) news(); show('shown', shown); show('none', !shown); say('whose', about(told, choice?.idea)); say('copy', 'Copy for my agent'); show('copy', choice?.idea);
  say('none-said', choice?.idea ? 'There are no rules for idea ' + choice.idea + ' yet. Your agent writes them and hands them in, and they appear here for you to read. Or choose an example, and the try counts for this idea.' : 'Choose an example, or the rules of an earlier run.');
  const draft = shown?.place === 'draft'; say('rules-name', draft ? 'Is this what you meant?' : 'Is this what you want to test?');
  say('from', !shown ? '' : draft ? 'Draft ' + shown.name + ', ' + clock(shown.time) + '. Read each rule before you run it. Orange marks what your agent says it added to your idea.' : shown.place === 'example' ? 'An example. It shows the language and is no trading advice.' : 'The rules of run ' + shown.name + '.'); if (!shown) return;
  show('note', shown.note); say('note', shown.note ? 'Your agent says: ' + shown.note : ''); show('table', shown.parts); show('meaning', shown.terms?.length); $('table').classList.toggle('drafted', draft);
  $('parts').replaceChildren(...rows(shown.parts ?? [], draft).map(({ part, span, word, text, from }) => { const th = part && make('th', '', part); if (th) { th.scope = 'rowgroup'; th.setAttribute('rowspan', String(span)); } return make('tr', from === 'Agent' ? 'added' : '', ...(th ? [th] : []), make('td', '', ...(word ? [make('b', 'join', word), ' '] : []), text), make('td', 'by', from)); }));
  $('terms').replaceChildren(...(shown.terms ?? []).map((text) => make('li', '', text)));
  say('mistake', shown.error ? ended('These rules can’t run: ' + shown.error) : ''); say('source', shown.source); if (shown.error) $('code').open = true;
  show('data-from', told.snapshots.length > 1); fill($('snapshot'), told.snapshots.map((s) => [s.name, (s.made_up ? 'Made-up data' : 'Real data') + ', ' + s.name.slice(0, 12), s.name === choice.snapshot]), (o) => option(...o));
  say('no-data', told.no_data ? ended('No run can start: ' + told.no_data) : ''); takes();
}
function takes() {
  const s = snapshot(), box = $('coins'), had = box.contains(document.activeElement) && document.activeElement.value;
  box.replaceChildren(...(s?.coins ?? []).map((c) => { const i = make('input', ''); Object.assign(i, { type: 'checkbox', value: c.pair, checked: choice.pairs.includes(c.pair), disabled: Boolean(c.why) }); i.onchange = () => { choice.pairs = s.coins.map((x) => x.pair).filter((p) => p === c.pair ? i.checked : choice.pairs.includes(p)); takes(); }; return make('label', 'tick', i, coins([c.pair]) + (c.why ? ' (' + c.why + ')' : '')); })); if (had) [...box.children].map((l) => l.children[0]).find((i) => i.value === had)?.focus();
  const all = common((s?.coins ?? []).filter((c) => choice.pairs.includes(c.pair)));
  say('days-name', s?.made_up ? 'Made-up days' : 'Practice days'); for (const [id, i] of [['first', 0], ['last', 1]]) { if ($(id).value !== choice.days[i]) $(id).value = choice.days[i]; $(id).min = all?.[0] ?? ''; $(id).max = all?.[1] ?? ''; }
  say('days-said', all ? 'These coins have data together from ' + day(all[0]) + ' to ' + day(all[1]) + '.' : '');
  for (const [id, k] of [['wallet', 'wallet'], ['stake', 'stake_amount'], ['open', 'max_open_trades']]) if (number(id) !== choice[k]) $(id).value = Number.isNaN(choice[k]) ? '' : choice[k];
  fill($('idea'), [['', 'No idea', !choice.idea], ...[...told.ideas].reverse().map((i) => [String(i.number), i.number + '. ' + short(i.reason), i.number === choice.idea])], (o) => option(...o)); $('idea').disabled = shown.idea !== null; say('idea-said', shown.idea !== null ? 'These rules belong to this idea, so the try counts for it.' : 'The try is counted for the idea you name.');
  settled();
}
/* An agent has handed in rules for this idea since these were opened */
function news() { const n = newer(told, shown, choice?.idea, known); show('new', shown && n); if (n) say('new-said', 'Your agent has handed in new rules' + (choice?.idea ? ' for idea ' + choice.idea : '') + ': draft ' + n.number + '.'); return n; }
async function drafts() {
  if (step !== 'rules' || !choice) return; const j = await ask('/api/drafts'); if (!j.drafts || JSON.stringify(j.drafts) === JSON.stringify(told.drafts)) return;
  told.drafts = j.drafts; if (!shown && choice.idea) { const n = newer(told, null, choice.idea, known); if (n) { visit('#draft-' + n.number); return; } } menu(); if (shown) settled(); else news();
}
/* Whether Run is on, and what this try would be */
function settled() {
  const s = snapshot(), t = tries(told, choice.idea, Boolean(s?.made_up)), unread = news(), why = shown.error || told.no_data ? ' ' : unread ? 'Look at the new rules first, or stay with these.' : wrong(s, choice), same = !why && twin(told.jobs, shown.source, choice.idea, s.made_up, choice);
  say('tries', t.text); say('whose', about(told, choice.idea)); $('run').disabled = Boolean(why) || t.full !== null || starting; say('run', s?.made_up ? 'Run on made-up days' : 'Run on practice days');
  $('ready').replaceChildren(...(starting ? ['Starting…'] : why ? [why.trim()] : t.full !== null ? ['No try is left. ', link('/research' + (t.full === 'all' ? '' : '#' + t.full), 'Change the limit on Research')] : ['The try is counted for good, whatever comes out.']));
  show('twin', same); if (same) $('twin').replaceChildren('Run ' + same.number + ' took just the same. Again would give the same answer and use one more try. ', link('#watch-' + same.number, 'Open run ' + same.number));
}
async function run() {
  if ($('run').disabled) return; const here = document.activeElement === $('run'); starting = true; say('refused', ''); settled();
  const { days: [first_day, last_day], ...rest } = choice, r = await ask('/api/run', { method: 'POST', body: JSON.stringify({ place: shown.place, name: shown.name, fingerprint: shown.fingerprint, first_day, last_day, newest: told.newest, drafts: known, ...rest }) }); starting = false;
  if (r.job && !r.error) { visit('#watch-' + r.job); return; }
  if (r.rules) { const j = await ask('/api/drafts'); if (j.drafts) told.drafts = j.drafts; known = told.drafts[0]?.number ?? 0; shown = r.rules; rules(); }
  $('refused').replaceChildren((r.lost ? ASK : r.error) + ' ', ...(r.lost ? [link('/backtest', 'Open Backtest')] : r.kind === 'limit' ? [link('/research' + (r.idea ? '#' + r.idea : ''), 'Change the limit on Research')] : r.job ? [link('/backtest#' + r.job, 'Open run ' + r.job)] : [])); settled();
  if (here) $($('run').disabled ? 'rules-name' : 'run').focus(); // a button that is off loses it
}

/* ---------- 2 watch ---------- */
let poll = null; // the question that is on its way. If another run is opened meanwhile, its answer is dropped
async function look() {
  if (poll || !job || (job.state !== 'running' && now)) return; const mine = poll = {}, late = () => poll !== mine;
  try {
    const of = job.number, j = await ask('/api/jobs/' + of + '?after=' + steps.length); if (late()) return;
    if (j.error) { say('problem', j.error); return; } say('problem', '');
    const live = now !== null; steps.push(...j.steps); job = j;
    if (!going()) { const r = steps.at(-1)?.saved ? await ask('/api/runs/' + of) : null; if (late()) return; saved = r?.trades ? r : null; if (live) { const t = await ask('/api/work'); if (late()) return; if (!t.error) told = t; } }
    made(); watched(); if (!going() && live && step === 'watch') { go('watch', false); if (now.l && !still()) play(); }
  } finally { if (!late()) poll = null; }
}
async function watch(n) {
  const mine = turn += 1; pause(); poll = null; job = { number: n, state: 'running' }; steps = []; saved = now = null; at = 0; sure = false; look_(); await look(); if (mine !== turn) return;
  if (job.kind && (job.exam || job.kind !== 'backtest')) { location.href = '/backtest#' + n; return; }
  if (!job.kind) { job = null; go('rules', false); if (!shown) rules(); return; }
  go('watch'); chat(job.idea ?? 0);
}
const look_ = () => { say('watch-name', 'Run ' + job.number); say('watch-said', ''); $('stages').replaceChildren(); show('film', false); show('see', false); show('stop', false); show('sure', false); };
function made() {
  const r = read(job, steps), a = account(r, job.wallet), trades = !going() && saved && a && !r.missing ? placed(saved.trades, r) : null;
  now = { run: r, a, trades, l: trades && a.days.length > 1 ? lanes(a, trades, .02) : null }; at = now.l ? a.days.length - 1 : 0;
}
function watched() {
  const { run: r, l, a, trades } = now, over = !going(), done = job.state === 'done';
  say('watch-name', 'Run ' + job.number + (over ? done ? ', day by day' : job.state === 'failed' ? ' failed' : ' was stopped' : job.stopping ? ' is stopping' : ' is going')); say('whose', about(told, job.idea) || job.strategy);
  say('watch-said', !over ? 'The account and the trades appear when the days are done. You can close this page: the run goes on.' : done ? l ? 'The run is saved. Here you see it trade.' : 'The run is saved, but there is no picture of it.' : job.state === 'failed' ? ended('Why: ' + (r.end?.why || 'the reason is in the log of the runner')) : r.end ? 'You stopped it. A try that had begun stays in the record and counts.' : 'The program that did it has ended.');
  show('stop', !over && !job.stopping); show('sure', !over && sure && !job.stopping); show('see', done && r.end?.costs); fill($('stages'), stages(job, steps), ([name, said, state]) => make('li', state, make('strong', '', name), make('span', '', said)));
  show('film', l); if (!l) return;
  const marks = ({ marks: all, y }) => lines(all.map((v) => ({ at: y(v), text: money(v).replace('.00', ''), zero: !v })));
  $('account').replaceChildren(...marks(l.money), picture('The account after ' + count(a.days.length) + ' days: ' + money(a.sums.at(-1)) + ' USDT', [['area', l.line.area], ['plus', l.line.plus], ['minus', l.line.minus]]));
  $('falls').replaceChildren(...lines(l.deep.map((v) => ({ at: v / l.deep.at(-1), text: v ? '−' + v + '%' : '0', zero: !v }))), picture('How far the account was below its highest balance', [['fallen', l.fallen], ['fell', l.falls]]));
  $('ends').replaceChildren(...(trades.length ? [...marks(l.each), picture(count(trades.length) + ' trades, each at the day it closed and with its result', [['won', l.won[0]], ['lost', l.lost[0]]])] : [make('p', 'nothing', 'No trade')]));
  $('slider').max = a.days.length - 1; $('lanes').classList.toggle('film', true); drawn();
}
/* The run until one day: what comes later is covered */
function drawn() {
  const { a, l, trades } = now, until = a.first + at, t = totals(a, within(trades, [a.first, until]), [a.first, until]), last = at === a.days.length - 1;
  $('lanes').style.setProperty('--cut', pc(1 - l.x(until + 1))); $('slider').value = at; $('slider').setAttribute('aria-valuetext', day(date(until))); say('date', day(date(until)));
  $('now').replaceChildren(...figures([['Account', (job.wallet + a.sums[at]).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })], ['Since the start', money(a.sums[at])], ['Trades', count(t.trades)], ['Largest fall', (100 * t.fall).toFixed(1) + '%']]));
  $('log').replaceChildren(...told_(trades, until).map((x) => make('div', x.won ? 'violet' : '', x.text))); say('play', film ? 'Pause' : last ? 'Replay' : 'Play'); say('speed', speed + 'x'); $('speed').setAttribute('aria-label', 'Speed: ' + speed + ' times');
}
function pause() { clearInterval(film); film = null; if (now?.l) drawn(); }
function play() { clearInterval(film); if (at >= now.a.days.length - 1) at = 0; film = setInterval(() => { at = Math.min(now.a.days.length - 1, at + 3 * speed); if (at === now.a.days.length - 1) pause(); else drawn(); }, 100); drawn(); }

/* ---------- 3 the answer ---------- */
function answered() {
  const { run: r, trades } = now, [, real, twice] = r.end.costs, honest = r.end.honest ?? {}, won = trades?.filter((t) => t.profit > 0).length, own_ = told.ideas.find((i) => i.number === job.idea);
  say('word', !real.trades ? 'No trade' : real.profit > 0 ? 'Earned, but on days you know' : real.profit < 0 ? 'Lost money after costs' : 'Neither earned nor lost');
  say('reason', when(job) + (own_ ? ' Idea ' + job.idea + ' has used ' + count(own_[job.made_up ? 'made_up' : 'tries']) + (own_.most == null ? '' : ' of ' + count(own_.most)) + ' tries.' : '') + (real.profit > 0 ? ' A good result here proves nothing yet: only new days can.' : ''));
  const figure = (v) => v == null ? '–' : money(v);
  rolled($('sums'), () => $('sums').replaceChildren(...figures([['Result, USDT', money(real.profit)], ['Just holding', figure(honest.holding)], ['At double fees', figure(twice?.profit)], ['Trades won', won === undefined ? '–' : count(won) + ' of ' + count(trades.length)], ['Largest fall', honest.worst_fall_share == null ? '–' : (100 * honest.worst_fall_share).toFixed(1) + '%']])));
  const all = trades?.reduce((s, t) => s + move(t), 0); show('went', trades?.length); if (trades?.length) $('costs').replaceChildren(...bars([['Price moves', all], ['Costs', real.profit - all], ['After real costs', real.profit]]));
  fill($('words'), saved?.words ?? [], (text) => make('p', '', text)); $('all').href = '/backtest#' + job.number; say('left', '');
}

/* ---------- the page ---------- */
async function come() {
  const where = place(location.hash); if (where?.place === 'watch') { await watch(Number(where.name)); return; }
  await open(where ?? { place: 'example', name: told.examples[0] });
}
const set = (id, does) => { $(id).onchange = () => { does(); takes(); }; };
$('which').onchange = (e) => { if (e.target.value) visit('#' + e.target.value); };
set('snapshot', () => { const s = told.snapshots.find((x) => x.name === $('snapshot').value); Object.assign(choice, { snapshot: s.name, ...first(s) }); });
set('first', () => { choice.days = [$('first').value, choice.days[1]]; }); set('last', () => { choice.days = [choice.days[0], $('last').value]; });
for (const [id, k] of [['wallet', 'wallet'], ['stake', 'stake_amount'], ['open', 'max_open_trades']]) set(id, () => { choice[k] = number(id); });
set('idea', () => { choice.idea = Number($('idea').value) || null; chat(choice.idea ?? 0); });
$('run').onclick = run; $('newer').onclick = () => visit('#draft-' + newer(told, shown, choice.idea, known).number);
$('stay').onclick = () => { known = told.drafts[0].number; settled(); $('run').focus(); };
$('copy').onclick = async () => { try { await navigator.clipboard.writeText(asked(choice.idea)); say('copy', 'Copied, paste it in Claude Code'); } catch { say('copy', 'The browser doesn’t allow copying'); } };
$('to-rules').onclick = async () => { if (!shown && job) { visit('#run-' + job.number); return; } go('rules'); if (shown) settled(); };
$('to-watch').onclick = () => go('watch'); $('to-answer').onclick = $('see').onclick = () => { answered(); go('answer'); };
$('play').onclick = () => film ? pause() : play(); $('speed').onclick = () => { speed = { 1: 3, 3: 8, 8: 1 }[speed]; drawn(); }; $('slider').oninput = (e) => { at = Number(e.target.value); pause(); };
$('stop').onclick = () => { sure = true; show('sure', true); $('no').focus(); }; $('no').onclick = () => { sure = false; show('sure', false); $('stop').focus(); };
$('yes').onclick = async () => { sure = false; const j = await ask('/api/jobs/' + job.number + '/stop', { method: 'POST' }); if (j.error) say('problem', j.error); else job.stopping = true; watched(); $('watch-name').focus(); };
$('change').onclick = () => { visit('#run-' + job.number); write('I want to change one thing: '); }; $('leave').onclick = () => say('left', 'Fine. Nothing is deleted: the rules, the run and its try stay in the record.');
const again = async () => { const t = await ask('/api/work'); if (!t.error) told = t; await come(); }; addEventListener('hashchange', again);

told = await ask('/api/work');
if (told.error) say('problem', told.error); else { await come(); rise(); setInterval(look, 1000); setInterval(drafts, 2000); moved($('stages'), [{ opacity: 0 }, { opacity: 1 }]); }
