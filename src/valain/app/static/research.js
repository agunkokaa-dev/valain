/* The Research page (P10.7): the runs of an idea side by side, next to what luck alone would give. */
import { look as backup } from '/static/backup.js';
import { coins, count, money, some, span, ticks } from '/static/runs.mjs';
import { changed, compared, dots, fell, left, live, result } from '/static/tries.mjs';

const $ = (id) => document.getElementById(id);
const make = (tag, cls, ...inside) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...inside); return e; };
const pc = (v) => (v * 100).toFixed(2) + '%', DRAWN = 12, KINDS = { backtest: 'Backtest', hyperopt: 'Search for values', verdict: 'Verdict' };
const clock = (t) => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) + ', ' + new Date(t).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });

let all = null, chosen = null, typed = false, turn = 0; // typed: a limit that isn't saved yet. turn: an answer for an idea that isn't shown any more is dropped
const tries = new Map(); // of the runs that have ended

async function ask(url, sent) {
  try { return await (await fetch(url, sent && { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(sent) })).json(); } catch { return { error: 'The Valain app doesn’t answer. Is its window still open?' }; }
}
const key = () => { const asked = location.hash.slice(1); return asked === 'none' || all.ideas.some((i) => String(i.number) === asked) ? asked : String(all.ideas.at(-1)?.number ?? 'none'); };
/* Put in only what is new, so that a run that goes on takes no focus away and closes no list */
function fill(box, list, build) {
  const text = JSON.stringify(list), at = box.contains(document.activeElement) && document.activeElement.getAttribute('href');
  if (box.dataset.shown === text) return;
  box.dataset.shown = text; box.replaceChildren(...list.map(build)); if (at) box.querySelector('[href="' + CSS.escape(at) + '"]')?.focus();
}
const runs = () => all.runs.filter((r) => String(r.idea ?? 'none') === key());

function table(mine) {
  $('table').hidden = !mine.length; $('norun').hidden = mine.length > 0;
  fill($('runs'), mine, (r, i) => {
    const got = result(r), h = r.honest || {}, th = make('th', '', make('span', 'what', r.number + '. ' + changed(mine, i)), make('span', 'soft', KINDS[r.kind] + ' of ' + r.strategy + ' on ' + coins(r.pairs) + (r.days ? ', ' + span(r.days) : '') + (r.made_up ? ', made-up data' : '') + '. ' + clock(r.time) + '.'));
    const watch = make('a', '', 'Steps'), page = make('a', '', 'Trades'), links = make('td', '', watch); th.scope = 'row';
    watch.href = '/backtest#' + r.number; watch.setAttribute('aria-label', 'Steps of run ' + r.number);
    if (r.saved) { page.href = '/practice/' + encodeURIComponent(r.saved); page.target = '_blank'; page.rel = 'noopener'; page.setAttribute('aria-label', 'Trades of run ' + r.number + ', in a new tab'); links.append(' ', page); }
    const state = { running: 'running', failed: 'failed', stopped: 'stopped' }[r.state];
    return make('tr', '', th, make('td', '', r.tries == null ? 'not known' : count(r.tries)), make('td', 'much', got ? money(got.profit) : state || '–'), make('td', '', h.fall_share == null ? '–' : fell(r) == null ? 'not known' : (fell(r) * 100).toFixed(1) + '%'), make('td', '', h.holding == null ? '–' : money(h.holding)), links);
  });
}

async function picture(mine) {
  const now = turn, drawn = mine.slice(0, DRAWN).reverse();
  for (const r of drawn) if (!tries.has(r.number)) {
    const j = await ask('/api/jobs/' + r.number); if (now !== turn) return;
    const d = dots(j.steps || []); if (r.state === 'running') r.dots = d; else if (j.steps) tries.set(r.number, d);
  }
  const of = (r) => tries.get(r.number) || r.dots || { tuned: [], whole: [] };
  const seen = drawn.filter((r) => of(r).tuned.length + of(r).whole.length);
  $('luck').hidden = !seen.length; if (!seen.length) return;
  if (!seen.some((r) => r.number === chosen)) chosen = seen.at(-1).number;
  const values = seen.flatMap((r) => [...of(r).tuned, ...of(r).whole, ...(r.luck ? [r.luck.sharpe] : [])]), marks = ticks(Math.min(0, ...values), Math.max(0, ...values));
  const low = marks[0], high = marks.at(-1), y = (v) => (high - v) / (high - low), wide = 1 / seen.length;
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), label = make('div', '');
  svg.setAttribute('viewBox', '0 0 1000 1000'); svg.setAttribute('preserveAspectRatio', 'none'); svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', 'The tries of ' + some(seen.length, 'run', 'runs') + ', and the luck line of each verdict. The sentence below says how they compare.');
  const draw = (d, cls) => { const p = document.createElementNS(svg.namespaceURI, 'path'); p.setAttribute('d', d); p.setAttribute('class', cls); svg.append(p); };
  const axis = marks.flatMap((m) => { const l = make('i', m ? 'rule' : 'rule zero'), s = make('span', 'mark', String(Number(m.toPrecision(6))).replace('-', '−')); l.style.top = s.style.top = pc(y(m)); return [l, s]; });
  seen.forEach((r, i) => {
    const { tuned, whole } = of(r), n = tuned.length + whole.length, x = (k) => (i + .04 + .92 * (k + .5) / n) * wide * 1000, on = r.number === chosen ? '' : ' dim';
    const path = (list, from) => list.map((v, k) => 'M' + x(from + k).toFixed(1) + ' ' + (y(v) * 1000).toFixed(1) + 'h.01').join('');
    draw(path(tuned, 0), 'tuned' + on); draw(path(whole, tuned.length), 'whole' + on);
    if (r.luck) { draw('M' + ((i + .04) * wide * 1000).toFixed(1) + ' ' + (y(r.luck.sharpe) * 1000).toFixed(1) + 'H' + ((i + .96) * wide * 1000).toFixed(1), 'luck-line' + on); if (r.number === chosen) { label.className = 'luck-mark'; label.textContent = 'Luck'; Object.assign(label.style, { left: pc((i + .04) * wide), top: pc(y(r.luck.sharpe)) }); } }
  });
  $('dots').replaceChildren(...axis, svg, ...(label.textContent ? [label] : []));
  const at = $('picks').contains(document.activeElement) && document.activeElement.textContent;
  $('picks').replaceChildren(...seen.map((r) => { const b = make('button', '', String(r.number)); b.type = 'button'; b.setAttribute('aria-pressed', String(r.number === chosen)); b.setAttribute('aria-label', 'Run ' + r.number); b.onclick = () => { chosen = r.number; turn += 1; picture(mine); }; return b; }));
  if (at) [...$('picks').children].find((b) => b.textContent === at)?.focus();
  const r = seen.find((x) => x.number === chosen), { text, numbers } = compared(r, of(r));
  $('compared').textContent = text; $('run-name').textContent = 'Run ' + r.number;
  $('numbers').replaceChildren(...[['Tuning tries', count(of(r).tuned.length)], ['Tries over all tested days', count(of(r).whole.length)], ...numbers].map(([k, v]) => make('div', '', make('dt', '', k), make('dd', '', v))));
  $('outcome').textContent = r.answer ? 'The verdict said ' + r.answer + '.' : '';
}

function you(mine) {
  const run = mine.find((r) => r.honest?.fall_share != null), budget = Math.max(0, Number($('budget').value) || 0), limit = Number($('loss').value), l = live(run, budget, limit), [bar, mark] = $('fall').children;
  $('share').textContent = limit + '%'; $('could').textContent = l.title; $('worst').textContent = l.text; $('fall').hidden = $('bar').hidden = l.share == null;
  $('starts').textContent = l.starts; $('fresh').hidden = !run?.honest.survival?.starts;
  if (l.share == null) return;
  bar.className = l.over ? 'over' : ''; bar.style.width = pc(Math.min(1, l.share / .4)); mark.style.left = pc(limit / 40);
  $('bar').textContent = 'Bar: deepest fall in run ' + run.number + (run.made_up ? ', on made-up data' : '') + ', the newest with a result. Upright line: your limit. A real fall can be deeper.';
}

function draw() {
  const mine = runs(), idea = all.ideas.find((i) => String(i.number) === key()), real = mine.filter((r) => !r.made_up);
  const none = !all.ideas.length && !all.runs.length;
  $('none').hidden = !none; $('idea').hidden = none; $('choose').hidden = none; if (none) return;
  const names = [...all.ideas].reverse().map((i) => [i.number, i.number + '. ' + i.reason.split('\n')[0].slice(0, 60)]);
  if (all.runs.some((r) => r.idea == null) || !all.ideas.length) names.push(['none', 'Runs without an idea']);
  names.forEach((n) => n.push(String(n[0]) === key())); fill($('which'), names, ([value, text, on]) => { const o = make('option', '', text); o.value = value; o.selected = on; return o; });
  $('title').textContent = idea ? 'Idea ' + idea.number : 'Runs without an idea';
  $('seen').textContent = idea ? idea.coin + ' at ' + idea.price.toLocaleString('en-US', { maximumFractionDigits: 10 }) + ', ' + clock(idea.time) : '';
  $('reason').textContent = idea ? idea.reason : 'Your agent didn’t name an idea for these runs, so their tries are counted for none.';
  $('used').textContent = 'Try as often as you like. ' + some(real.length, 'run', 'runs') + ' so far' + (idea ? ', ' + some(idea.tries, 'try', 'tries') + ' counted' + (idea.exams ? ', those of exams too.' : '.') : '.');
  $('exam').textContent = idea?.exams ? 'Taken ' + (idea.exams === 1 ? 'once' : count(idea.exams) + ' times') + '. Its days and results aren’t shown here.' : 'Closed for now. Nobody looks at these days.';
  $('made').hidden = real.length === mine.length;
  table(mine); you(mine); turn += 1; picture(mine);
  $('limit').hidden = !idea; if (!idea) return;
  if (!typed) $('most').value = idea.most ?? '';
  $('left').textContent = left(idea.tries, idea.most) + (idea.made_up ? ' On made-up data: ' + left(idea.made_up, idea.most) : '');
}

async function limit(most) {
  $('refused').textContent = ''; const idea = Number(key()), j = await ask('/api/limit', { idea, most });
  if (j.error) $('refused').textContent = j.error; else { all.ideas.find((i) => i.number === idea).most = j.most; typed = false; draw(); backup(); }
}
$('limit-form').onsubmit = (e) => { e.preventDefault(); if ($('most').value === '') { $('refused').textContent = 'Write a number, or press “No limit”.'; return; } limit(Number($('most').value)); };
$('most').oninput = () => { typed = true; history.replaceState(null, '', '#' + key()); }; // a new idea must not take this one's place now
$('free').onclick = () => limit(null);
$('which').onchange = (e) => { location.hash = e.target.value; };
addEventListener('hashchange', () => { chosen = null; typed = false; $('refused').textContent = ''; if (all) draw(); });

/* Kept in this browser only: neither the app's server nor the agent gets to know it. */
for (const [id, start] of [['budget', '1000'], ['loss', '10']]) {
  $(id).value = localStorage.getItem('valain-' + id) ?? start;
  $(id).oninput = () => { localStorage.setItem('valain-' + id, $(id).value); if (all) you(runs()); };
}

let known = '';
async function look() {
  const j = await ask('/api/research'); $('problem').textContent = j.error || '';
  if (!j.error && JSON.stringify(j) !== known) { all = j; draw(); known = JSON.stringify(j); } else if (!j.error && j.runs.some((r) => r.state === 'running')) { turn += 1; picture(runs()); }
}
for (;;) { await look().catch((e) => { $('problem').textContent = 'This page can’t show everything: ' + e.message; }); await new Promise((r) => setTimeout(r, 10000)); }
