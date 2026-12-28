/* The Research page (P10.7, P10.20): the runs of an idea or a strategy side by side, next to what luck alone would give. */
import { account, date, number, periods, together } from '/static/account.mjs';
import { look as backup } from '/static/backup.js';
import { $, ask, bars, button, clock, ended, figures, fill, lines, make, pc, picture as drawing, piles, say, show } from '/static/page.mjs';
import { KINDS, coins, count, day, money, random, read as retold, some, span, ticks, values } from '/static/runs.mjs';
import { about, added, changed, compared, dots, ends, entries, exact, fall, gone, heaped, laid, left, marked, moved, nearest, neighbours, nothing, nth, ratio, read, result, rows, settings, solid as turns, title, without } from '/static/tries.mjs';
import { CLAUDE, TEXTS, alike, answer, missing, twins } from '/static/chance.mjs';
import { APART, landscape, ridges } from '/static/scene.mjs';
import { space } from '/static/turn.mjs';
import { appear, dropped, grown, rise, still } from '/static/motion.mjs';

const DRAWN = 12, TONES = ['lay1', 'lay2', 'lay3', 'lay4'];
let all = null, chosen = null, typed = false, typedAll = false, turn = 0, retry = false; // typed: a limit that isn't saved yet, typedAll: the ceiling. turn: an answer for an idea that isn't shown any more is dropped. retry: something couldn't be drawn
let listed = DRAWN, ticked = null, adds = null; // listed: how many runs the table shows, ticked: whose accounts lie over each other, null until the human ticks one, adds: which run is held against the ceiling
const tries = new Map(), boxes = new Map(), lists = new Map(); // tries: of each run, `ended` if no more will come. boxes and lists: the box to tick and the list of all rules, of each run

const list = () => { const found = entries(all); return found.length ? found : [{ key: '', name: 'Runs without an idea', idea: null, runs: [] }]; };
const entry = () => { const found = list(), asked = location.hash.slice(1); return found.find((e) => e.key === asked) ?? found[0]; };
const runs = () => entry().runs, option = ([value, text, on]) => { const o = make('option', '', text); o.value = value; o.selected = on; return o; };
const scaled = (marks) => lines(marks.map(({ value, at }) => ({ at, text: exact(value), zero: !value })));
const of = (r) => tries.get(r.number) || { tuned: [], whole: [], maps: [], out: 0 };
/* Asks for the steps of a run, unless they are here and no more will come. What went wrong, or nothing. */
async function fetched(r) {
  const had = tries.get(r.number), now = turn; if (had?.ended || had?.turn === now) return ''; // once for each drawing of the page, though two parts of it need the same run
  const j = await ask('/api/jobs/' + r.number); if (!j.steps) return j.error;
  tries.set(r.number, { ...dots(j.steps), ...settings(j.steps), run: j.kind ? retold(j, j.steps) : null, wallet: j.wallet, turn: now, ended: r.state !== 'running' }); return '';
}

function table(mine) {
  $('table').hidden = !mine.length; $('norun').hidden = mine.length > 0;
  const some_ = mine.slice(0, listed), full = over(mine); show('rest', some_.length < mine.length); say('shown', count(some_.length) + ' of ' + some(mine.length, 'run', 'runs'));
  const at = document.activeElement, opened = [...lists].filter(([, l]) => l.open).map(([n]) => n), had = some_.map((r) => r.number).find((n) => boxes.get(n) === at || lists.get(n)?.firstChild === at), ticking = boxes.get(had) === at;
  fill($('runs'), some_, (r, i) => {
    const tick = make('input', ''); tick.type = 'checkbox'; tick.setAttribute('aria-label', 'Lay the account of run ' + r.number + ' over the others'); boxes.set(r.number, tick);
    tick.onchange = () => { const now = over(mine); ticked = tick.checked ? [...now, r.number] : now.filter((n) => n !== r.number); draw(); };
    const old = random(r) ? null : mine[i + 1], cut = old ? marked(old.source, r.source) : [], new_ = cut.filter((l) => l.some(([kind]) => kind)), text = (l) => make('div', '', ...l.map(([kind, words]) => make(kind || 'span', '', words + ' ')));
    const also = changed(mine, i), what = random(r) ? r.strategy : new_.length ? 'Changed rules' + (also.includes('. Also ') ? ', ' + also.split('. Also ')[1] : '') : also;
    const whole = make('details', 'rules', make('summary', '', 'All rules'), ...(old ? cut : marked(r.source, r.source)).map(text)); lists.set(r.number, whole);
    const got = result(r), h = r.honest || {}, th = make('th', '', tick, make('span', 'what', r.number + '. ' + what), ...(new_.length ? [make('div', 'rules', ...new_.map(text))] : []), whole, make('span', 'soft', KINDS[r.kind] + ' of ' + r.strategy + ' on ' + coins(r.pairs) + (r.days ? ', ' + span(r.days) : '') + (r.made_up ? ', made-up data' : '') + '. ' + clock(r.time) + '.'));
    const watch = make('a', '', 'Steps'), page = make('a', '', 'Trades'), links = make('td', '', watch); th.scope = 'row';
    watch.href = '/backtest#' + r.number; watch.setAttribute('aria-label', 'Steps of run ' + r.number);
    if (r.saved) { page.href = '/practice/' + encodeURIComponent(r.saved); page.target = '_blank'; page.rel = 'noopener'; page.setAttribute('aria-label', 'Trades of run ' + r.number + ', in a new tab'); links.append(' ', page); }
    const state = { running: 'running', failed: 'failed', stopped: 'stopped' }[r.state];
    return make('tr', '', th, make('td', '', r.tries == null ? 'not known' : count(r.tries)), make('td', 'much', got ? money(got.profit) : state || '–'), make('td', '', fall(r)), make('td', '', h.holding == null ? '–' : money(h.holding)), links);
  });
  for (const r of some_) { const box = boxes.get(r.number); if (opened.includes(r.number)) lists.get(r.number).open = true; box.checked = full.includes(r.number); box.disabled = !lays(r) || (full.length === 3 && !box.checked); } // a tick draws no row again, and a row that must be drawn again keeps what was open
  if (had) (ticking ? boxes.get(had) : lists.get(had).firstChild).focus();
}

/* The accounts of the ticked runs, or of the newest three at first */
const lays = (r) => r.kind !== 'hyperopt' && r.state !== 'failed', over = (mine) => ticked ? ticked.filter((n) => mine.some((r) => r.number === n && lays(r))) : mine.filter(lays).slice(0, 3).map((r) => r.number); // in the order of ticking, so a line keeps its colour
let lay = null, at = null; // lay: what lies over each other now, at: the day that is read
async function accounts(mine) {
  const now = turn, full = over(mine), runs_ = full.map((n) => mine.find((r) => r.number === n)), missing = [];
  for (const r of runs_) { const lost = await fetched(r); if (now !== turn) return; if (lost) { retry = true; if (!tries.has(r.number)) missing.push(ended('The account of run ' + r.number + ' can’t be shown: ' + lost)); } }
  const found = runs_.map((r) => ({ r, a: of(r).run && !of(r).run.missing ? account(of(r).run, of(r).wallet) : null })), known = found.filter(({ a }) => a?.days.length); for (const { r, a } of found) if (!a?.days.length && !missing.some((m) => m.includes(' ' + r.number + ' '))) missing.push('Run ' + r.number + ' has no account to show.');
  const key = JSON.stringify([full, missing, known.map(({ a }) => [a.first, a.days.length, a.sums.at(-1)])]); show('over', runs_.length); if (lay?.key === key) return; // nothing new: the day that is read stays
  show('unlike', new Set(known.map(({ r }) => JSON.stringify([r.pairs, r.days, r.made_up, r.snapshot]))).size > 1);
  lay = null; at = null; show('laid-touch', known.length); if (!known.length) { $('laid').replaceChildren(make('p', 'nothing', missing.join(' ') || 'Tick a run above')); $('laid-years').replaceChildren(); say('over-read', ''); return; }
  lay = { ...overlay('laid', known.map(({ r, a }) => ({ name: 'Run ' + r.number, a }))), known, missing, key }; told();
}
/* Accounts over each other, each with its name at its end. known: [{ name, a }], and the parts of the page are id and id-years */
function overlay(id, known) {
  const lay = together(known.map(({ a }) => a)), words = known.map(({ name }) => name).join(', ');
  const tags = known.map(({ name }, i) => ({ name, i, top: lay.ends[i][1] })).sort((a, b) => a.top - b.top); tags.forEach((t, k) => { if (k) t.top = Math.max(t.top, tags[k - 1].top + .07); });
  $(id).replaceChildren(...lines(lay.marks.map((v) => ({ at: lay.y(v), text: '', zero: !v }))), ...lay.marks.map((v) => { const s = make('span', 'inside', money(v).replace('.00', '')); s.style.top = pc(lay.y(v)); return s; }), drawing('The accounts of ' + words, lay.lines.map((d, i) => [TONES[i], d])), ...tags.map(({ name, i, top }) => { const s = make('span', 'mark ' + TONES[i], name); s.style.top = pc(top); return s; }));
  $(id + '-years').replaceChildren(...periods({ first: lay.first, last: lay.last }).filter(([, from], i, list_) => i === list_.length - 1 || lay.x(list_[i + 1][1]) - lay.x(from) > .06).map(([name, from]) => { const s = make('span', '', name); s.style.left = pc(lay.x(from)); return s; })); return lay;
}
function told() {
  show('laid-cross', at !== null); if (at === null) { say('over-read', [...lay.missing, 'Move over the picture to read a day.'].join(' ')); return; }
  at = Math.max(lay.first, Math.min(lay.last, at)); $('laid-cross').style.left = pc(lay.x(at + 1));
  say('over-read', day(date(at)) + ': ' + lay.known.map(({ r, a }) => { const i = at - a.first; return 'run ' + r.number + (r.made_up ? ' (made-up data) ' : ' ') + (i < 0 ? 'not begun' : money(a.sums[Math.min(i, a.sums.length - 1)]) + ' USDT' + (i >= a.sums.length ? ' at its end' : '')); }).join(', ') + '.');
}
{
  const box = $('laid-touch'), live_ = (on) => $('over-read').setAttribute('aria-live', on);
  box.onpointermove = (e) => { if (!lay) return; const b = box.getBoundingClientRect(); live_('off'); at = lay.first + Math.floor((e.clientX - b.x) / b.width * (lay.last + 1 - lay.first)); told(); };
  box.onpointerleave = box.onblur = () => { at = null; if (lay) told(); };
  box.onkeydown = (e) => { const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (!step || !lay) return; e.preventDefault(); live_('polite'); at = (at ?? (step > 0 ? lay.first - 1 : lay.last + 1)) + step * (e.shiftKey ? 30 : 1); told(); };
}

const picture = (mine) => (async () => { const now = turn; await pictured(mine); if (now === turn) await accounts(mine); if (now === turn) landed(); })().catch((e) => { retry = true; $('problem').textContent = 'This page can’t show everything: ' + e.message; });
async function pictured(mine) {
  const now = turn, drawn = mine.slice(0, DRAWN).reverse(), lost = []; let failed = false;
  for (const r of drawn) {
    const why = await fetched(r); if (now !== turn) return;
    if (why) { failed = true; if (!tries.has(r.number)) lost.push('The settings of run ' + r.number + ' can’t be shown: ' + why); }
  }
  retry = failed;
  const seen = drawn.filter((r) => of(r).tuned.length + of(r).whole.length);
  $('luck').hidden = !seen.length; if (seen.some((r) => r.number === jump)) chosen = jump; else if (!seen.some((r) => r.number === chosen)) chosen = seen.at(-1)?.number;
  const r = seen.find((x) => x.number === chosen); if (!r) { map(null, [], lost.join(' ')); windows(null); return; }
  const values = seen.flatMap((r) => [...of(r).tuned, ...of(r).whole, ...(r.luck ? [r.luck.sharpe] : [])]), marks = ticks(Math.min(0, ...values), Math.max(0, ...values));
  const low = marks[0], high = marks.at(-1), y = (v) => (high - v) / (high - low), wide = 1 / seen.length;
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), label = make('div', '');
  svg.setAttribute('viewBox', '0 0 1000 1000'); svg.setAttribute('preserveAspectRatio', 'none'); svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', 'The tries of ' + some(seen.length, 'run', 'runs') + ', and the luck line of each verdict. The sentence below says how they compare.');
  const draw = (d, cls) => { const p = document.createElementNS(svg.namespaceURI, 'path'); p.setAttribute('d', d); p.setAttribute('class', cls); svg.append(p); };
  seen.forEach((r, i) => {
    const { tuned, whole } = of(r), n = tuned.length + whole.length, x = (k) => (i + .04 + .92 * (k + .5) / n) * wide * 1000, on = r.number === chosen ? '' : ' dim';
    const path = (list, from) => list.map((v, k) => 'M' + x(from + k).toFixed(1) + ' ' + (y(v) * 1000).toFixed(1) + 'h.01').join('');
    draw(path(tuned, 0), 'tuned' + on); draw(path(whole, tuned.length), 'whole' + on);
    if (r.luck) { draw('M' + ((i + .04) * wide * 1000).toFixed(1) + ' ' + (y(r.luck.sharpe) * 1000).toFixed(1) + 'H' + ((i + .96) * wide * 1000).toFixed(1), 'luck-line' + on); if (r.number === chosen) { label.className = 'luck-mark'; label.textContent = 'Luck'; Object.assign(label.style, { left: pc((i + .04) * wide), top: pc(y(r.luck.sharpe)) }); } }
  });
  $('dots').replaceChildren(...scaled(marks.map((value) => ({ value, at: y(value) }))), svg, ...(label.textContent ? [label] : []));
  const at = $('picks').contains(document.activeElement) && document.activeElement.textContent;
  $('picks').replaceChildren(...seen.map((r) => { const b = make('button', '', String(r.number)); b.type = 'button'; b.setAttribute('aria-pressed', String(r.number === chosen)); b.setAttribute('aria-label', 'Run ' + r.number); b.onclick = () => { chosen = r.number; turn += 1; picture(mine); }; return b; }));
  if (at) [...$('picks').children].find((b) => b.textContent === at)?.focus();
  const { text, numbers } = compared(r, of(r));
  $('compared').textContent = text; $('run-name').textContent = 'Run ' + r.number;
  $('numbers').replaceChildren(...figures([['Tuning tries', count(of(r).tuned.length)], ['Tries over all tested days', count(of(r).whole.length)], ...numbers]));
  $('outcome').textContent = r.answer ? 'The verdict said ' + r.answer + '.' : '';
  map(r, of(r).maps, [...lost, without(r, of(r).out)].filter(Boolean).join(' ')); windows(r);
}

/* The way to 3D (P10.25): it is far down, and only a few runs have it. jump: the run whose 3D picture the human asked for, until it is there. */
let jump = null;
function way(now) {
  const own = now.runs.slice(0, DRAWN).find(turns), other = own ? null : list().find((e) => e.runs.slice(0, DRAWN).some(turns)), r = own ?? other?.runs.find(turns); show('see-3d', r); show('way', now.runs.length);
  say('why-3d', own ? 'Run ' + own.number + ' tried many settings, so you can turn them in 3D.' : 'No 3D here: that needs a verdict or a search with one or two tuned values, and ' + (other ? 'these runs aren’t one.' : 'no run is one yet.')); say('see-3d', own ? 'See it in 3D' : 'Go to one in 3D');
  $('see-3d').onclick = () => { jump = r.number; flat = false; on = {}; if (own) { turn += 1; picture(runs()); } else location.hash = other.key; };
}
let fell = false; // the dots of “Against chance” fall once, and not before the page has its height: until then they are in view for a moment
function landed() {
  if (!fell) { fell = true; dropped($('piles')); appear($('twins')); }
  if (jump === null) return; jump = null; if ($('solid').hidden) return; $('map').scrollIntoView({ behavior: still() ? 'auto' : 'smooth' }); $('space').focus({ preventScroll: true });
}

/* The settings map (P10.13). on: what the human chose to see, for this run only. It starts with the fixed settings and the try farthest left, or in 3D with one value at what the first window chose: none is called the best. */
let on = {}, near = () => {}, grab = () => {}, held = () => {}, flat = false; // grab: a click in the 3D picture, held: it is turned, flat: the human wants no 3D, until the page is closed
function map(r, maps, lost) {
  $('map').hidden = !maps.length && !lost; $('lost').textContent = lost; $('map-name').textContent = title(r, maps); $('mapped').hidden = $('one').hidden = !maps.length; if (!maps.length) return;
  if (on.run !== r.number) on = { run: r.number };
  const { run } = of(r), one = Object.keys(maps[0].tries[0].params).length === 1, many = one && r.kind === 'verdict' && run ? maps.filter((m) => m.window !== null && run.windows[m.window - 1]) : [], picked = (m) => { const w = m.window === null ? null : run?.windows[m.window - 1]; return w?.params ? JSON.stringify(w.params) : null; }; // with one value there is a ridge for each window, so 3D begins with the first of them
  if (many.length > 1 && !flat && !on.view) on.view = String(many[0].window);
  const again = () => map(r, maps, lost), choose = (id, list, now) => fill($(id), list.map(([v, text]) => [v, text, v === now]), option);
  const seen = maps.find((m) => String(m.window) === on.view) || maps[0], names = Object.keys(seen.tries[0].params).map((p) => p.slice(2));
  const across = on.across || names[0], up = names.length < 2 ? null : on.up || names[1], { x, y, most, dots } = laid(seen.tries, r.source, across, up), stay = () => { on.view = String(seen.window); }; // what a human looks at isn't changed by a run that goes on
  choose('view', maps.map((m) => [String(m.window), m.window === null ? some(m.tries.length, 'fixed setting', 'fixed settings') : m.of === 1 ? 'This search' : 'Search in window ' + m.window + ' of ' + m.of]), String(seen.window));
  $('for-across').hidden = $('for-up').hidden = names.length < 3; choose('across', names.map((n) => [n, n]), across); choose('up', names.map((n) => [n, n]), up);
  $('view').onchange = (e) => { on = { ...on, view: e.target.value, dot: null }; again(); };
  $('across').onchange = (e) => { stay(); on.up = e.target.value === up ? across : up; on.across = e.target.value; again(); };
  $('up').onchange = (e) => { stay(); on.across = e.target.value === across ? up : across; on.up = e.target.value; again(); };
  $('about').textContent = about(r, seen.window === null);
  $('upwards').textContent = '↑ ' + (up ? ends(up, y) : 'Sharpe ratio per year'); $('sideways').textContent = '→ ' + ends(across, x);
  $('strength').textContent = 'The stronger the colour, the farther from 0. Full colour here: ' + ratio(most) + ' above or below it.';
  const marks = dots.map((d) => { const e = make('b', d.look); e.style.left = 'calc(' + pc(d.x) + ' + ' + d.beside + 'px)'; e.style.top = pc(d.y); e.style.setProperty('--much', pc(d.much)); return e; });
  const below = x.marks.map((m) => { const s = make('span', 'under', exact(m.value)); s.style.left = pc(m.at); return s; });
  const web = drawing('', [['web', 'M0 0']]), thread = web.firstChild; $('places').replaceChildren(...scaled(y.marks), web, ...below, ...marks);
  const row = heap(seen, dots, r), can = names.length === 2 ? dots.length > 1 : many.length > 1, solid = can && !flat && !(one && seen.window === null), luck = seen.window === null ? r.luck?.sharpe ?? null : null, w = seen.window === null ? null : run?.windows[seen.window - 1];
  show('ways', can); show('solid', solid); show('level', !solid); $('in-3d').setAttribute('aria-pressed', String(solid)); $('in-flat').setAttribute('aria-pressed', String(!solid));
  $('in-3d').onclick = () => { flat = false; if (one && seen.window === null) on.view = on.dot = null; else stay(); again(); }; $('in-flat').onclick = () => { flat = true; stay(); again(); };
  say('its-window', w?.params ? 'Window ' + seen.window + ' chose ' + values(w.params) + '.' + (w.profit === null ? '' : ' The unseen days after it brought ' + money(w.profit) + ' USDT.') : '');
  let shape = null; if (solid) {
    const found = one ? rows(run, maps, across, r.source) : null, scene = one ? ridges(found, across) : landscape(dots, luck), named = (list) => list.map((m) => ({ ...m, text: exact(m.value) })), within = (low, high, at) => named(ticks(low, high).filter((v) => v >= low - 1e-9 && v <= high + 1e-9).map((v) => ({ value: v, at: at(v) })));
    const step = one ? Math.ceil(found.list.length / 14) : 1; shape = { scene, x: { name: across, marks: one ? within(found.low, found.high, found.x) : named(x.marks) }, z: one ? { name: 'Test window', marks: found.list.map((v, i) => ({ value: v.window, at: i / (found.list.length - 1), text: String(v.window) })).filter((_, i) => i % step === 0) } : { name: up, marks: named(y.marks) }, y: within(scene.low, scene.high, () => 0), said: luck === null ? '' : 'Best by luck alone, ' + ratio(luck), window: one ? seen.window : null };
    say('solid-said', (one ? 'One ridge for each test window, the first at the back. A ring marks the value it chose: violet if the unseen days after it earned, white if they didn’t, grey if there is no result yet. ' : 'The two values are the ground. ' + (luck === null ? '' : 'The grey sheet is what the best of all tries counted by then would reach by luck alone. ')) + 'The height is the Sharpe ratio per year, and the ground is 0. Every corner off the ground is one saved try. ' + (one ? 'The line between two tries only joins them:' : 'Only tries at most ' + Math.round(APART * 100) + '% of the ranges apart are joined:') + ' between them nothing is known. Heights are easier to compare in “Flat”.');
  }
  $('places').setAttribute('aria-label', some(dots.length, 'try', 'tries') + ' by ' + (up ? across + ' and ' + up : across) + '. The slider below goes through them, and says the numbers of each.');
  const slider = $('one-try'), pick = (i) => {
    const d = dots[i]; on.dot = JSON.stringify(d.params); marks.forEach((m, k) => m.classList.toggle('picked', k === i)); slider.value = i + 1;
    const near_ = nearest(dots, i, r.source), p = (v) => (v * 1000).toFixed(1); thread.setAttribute('d', near_.map((k) => 'M' + p(d.x) + ' ' + p(d.y) + 'L' + p(dots[k].x) + ' ' + p(dots[k].y)).join('')); marks.forEach((m, k) => m.classList.toggle('near', near_.includes(k))); say('around', neighbours(dots, near_)); row(i, near_);
    if (shape) turning.show({ ...shape, run: r.number, id: on.dot, near: near_.map((k) => JSON.stringify(dots[k].params)) });
    slider.setAttribute('aria-valuetext', read(d) + '. ' + neighbours(dots, near_)); $('which-try').textContent = nth(dots, i); $('its-values').textContent = values(d.params);
    $('its-numbers').replaceChildren(...figures([['Sharpe ratio per year', ratio(d.sharpe)], ['Trades', count(d.trades)], ['After costs, USDT', money(d.profit)]]));
  };
  held = stay; slider.max = dots.length; slider.oninput = () => { stay(); pick(slider.value - 1); }; pick(Math.max(0, dots.findIndex((d) => JSON.stringify(d.params) === (on.dot ?? picked(seen)))));
  grab = (t) => { if (!t) return; if (t.window === null) stay(); else on.view = String(t.window); on.dot = t.id; again(); };
  near = (e) => { const b = $('places').getBoundingClientRect(), far = (d) => Math.hypot(b.x + d.x * b.width + d.beside - e.clientX, b.y + d.y * b.height - e.clientY); stay(); pick(dots.reduce((a, d, i) => far(d) < far(dots[a]) ? i : a, 0)); };
}
$('places').onpointermove = $('places').onpointerdown = (e) => near(e);
const turning = space($('space'), $('canvas'), $('turns').children, (t) => grab(t), () => held());
/* The same tries in a row. Gives what marks the chosen one and its neighbours. */
function heap(seen, dots, r) {
  const { marks, spots, high, luck } = heaped(dots, seen.window === null ? r.luck?.sharpe ?? null : null), step = 1 / Math.max(12, high + 1), y = (s) => 1 - (s.under + .5) * step, p = (v) => (v * 1000).toFixed(1), path = (which) => spots.filter((_, i) => which(dots[i], i)).map((s) => 'M' + p(s.x) + ' ' + p(y(s)) + 'h.01').join('');
  const svg = drawing('', [['minus', path((d) => d.sharpe <= 0)], ['plus', path((d) => d.sharpe > 0)], ['near', 'M0 0']]), beside = svg.children[svg.children.length - 1], me = make('b', 'me'), line = make('i', 'best'), word = make('span', 'luck-word', 'Best by luck alone, ' + ratio(r.luck?.sharpe ?? 0));
  if (luck !== null) { line.style.left = pc(luck); word.style.right = pc(1 - luck); }
  $('heap').replaceChildren(...marks.map((m) => { const s = make('span', 'under', exact(m.value)); s.style.left = pc(m.at); return s; }), svg, ...(luck === null ? [] : [line, word]), me);
  $('heap').setAttribute('aria-label', some(dots.length, 'try', 'tries') + ' by Sharpe ratio, from ' + ratio(Math.min(...dots.map((d) => d.sharpe))) + ' to ' + ratio(Math.max(...dots.map((d) => d.sharpe))) + '.');
  say('heap-said', luck !== null ? 'The orange line is what the best of all tries counted by then would reach by luck alone. ' + count(dots.filter((d) => d.sharpe > r.luck.sharpe).length) + ' of these ' + count(dots.length) + ' lie above it. Being above it is no proof.' : seen.window === null ? 'There is no luck line for this verdict.' : 'These tries saw fewer days than the luck line stands for, so it isn’t drawn here.');
  return (i, near_) => { me.style.left = pc(spots[i].x); me.style.top = pc(y(spots[i])); beside.setAttribute('d', path((_, k) => near_.includes(k)) || 'M0 0'); };
}
/* Window by window (P10.20) */
let value = null;
function windows(r) {
  const names = r && r.kind === 'verdict' ? Object.keys(of(r).maps.find((m) => m.window !== null)?.tries[0].params ?? {}).map((k) => k.slice(2)) : [], run = r && of(r).run; show('by-window', false); if (!names.length || !run) return;
  if (!names.includes(value)) value = names[0]; show('for-value', names.length > 1); fill($('value'), names.map((n) => [n, n, n === value]), option); $('value').onchange = (e) => { value = e.target.value; windows(r); };
  const found = rows(run, of(r).maps, value, r.source), p = (v) => (v * 1000).toFixed(1); if (!found.list.length) return; show('by-window', true); say('value-range', '→ ' + ends(value, found)); say('moved', moved(found, value));
  fill($('by'), found.list.map((w) => [w, value, found.low, found.high]), ([w]) => {
    const path = (up) => w.tries.filter((t) => t.sharpe > 0 === up).map((t) => 'M' + p(found.x(t.params['p_' + value])) + ' 500h.01').join(''), ring = make('b', 'ring'), box = make('div', 'plot', drawing('', [['minus', path(false)], ['plus', path(true)]])), th = make('th', '', String(w.window), make('span', 'soft', span(w.test))); th.scope = 'row';
    if (w.chosen !== null) { ring.style.left = pc(found.x(w.chosen)); box.append(ring); }
    return make('tr', '', th, make('td', '', box), make('td', 'much', w.chosen === null ? '–' : exact(w.chosen)), make('td', w.profit > 0 ? 'much violet' : 'much', w.profit === null ? '–' : money(w.profit)));
  });
}

/* Against chance (P10.21): all 120 together, and one idea beside its random twins */
let twin = null, pairing = 0, unpaired = false; // twin: the idea that the human chose; without one it is the strategy shown above, or the first. unpaired: an account couldn't be had, so it is asked for again
function chance(now) {
  const number = twin ?? (CLAUDE.findIndex((t) => t.name === now.key) + 1 || 1), four = twins(number), named = (t) => t.claude ? t.number + '. ' + t.name : 'Random rule ' + t.number, there = four.filter((t) => t.usdt !== null);
  show('chance', true); say('chance-said', answer()); say('chance-few', missing()); fill($('twin'), CLAUDE.map((t) => [String(t.number), named(t), t.number === number]), option);
  if ($('piles').dataset.shown !== String(number)) { $('piles').dataset.shown = number; show('twins-over', false); say('twins-lost', ''); piles($('piles'), TEXTS, { both: true, lit: (t) => four.includes(t) }); const rows_ = () => $('twins').replaceChildren(...bars(there.map((t) => [named(t), t.usdt, some(t.trades, 'trade', 'trades') + ', ' + (t.earned ? 'earned' : t.few ? 'too few to count' : 'didn’t earn')]))); if (fell) grown($('twins'), rows_); else rows_(); }
  twinned(four, named);
}
async function twinned(four, named) {
  const mine = pairing += 1, runs_ = four.map((t) => t.usdt === null ? null : all.runs.filter((r) => r.strategy === t.name && alike(r) && Math.abs((result(r)?.profit ?? NaN) - t.usdt) < .01).at(-1)), known = [], lost = []; let failed = false; // the very run of the check: its result is the one in the table
  for (const [i, r] of runs_.entries()) if (r) { const why = await fetched(r); if (mine !== pairing) return; if (why) { failed = true; if (!tries.has(r.number)) { lost.push(ended('The account of ' + (four[i].claude ? 'the idea' : 'No. ' + four[i].number) + ' can’t be shown: ' + why)); continue; } } const run = of(r).run, a = run && !run.missing ? account(run, of(r).wallet) : null; if (a?.days.length) known.push({ name: four[i].claude ? 'Idea' : 'No. ' + four[i].number, a }); }
  unpaired = failed; const none = four.filter((t) => t.usdt === null), key = known.map((k) => k.name).join(); show('twins-over', known.length); if ($('twins-laid').dataset.shown !== key + four[0].number && known.length) { $('twins-laid').dataset.shown = key + four[0].number; overlay('twins-laid', known); }
  say('twins-lost', [...none.map((t) => named(t) + ' has no result: it had 10 trades or fewer.'), ...lost, ...(known.length + none.length + lost.length < 4 ? [(known.length ? 'Not all' : 'None') + ' of these accounts can be shown here: their files aren’t on this PC or can’t be read.'] : [])].join(' '));
}
$('twin').onchange = (e) => { twin = Number(e.target.value); chance(entry()); };

function room() {
  const more = adds?.[0] ?? 0, b = added(all.tries, all.most, more), [used, new_] = $('room').children; show('room', all.most != null); used.style.width = pc(b.used); new_.style.left = pc(b.used); new_.style.width = pc(b.more); new_.className = b.past ? 'more over' : 'more';
  say('adds', adds ? adds[1] + (more === 1343 ? ' on BTC and SOL adds up to ' : ' adds ') + some(more, 'try', 'tries') + '. ' + b.text : 'Press one. It starts nothing.'); for (const e of $('what-if').children) if (e.dataset.tries) e.setAttribute('aria-pressed', String(Number(e.dataset.tries) === more));
}
function draw() {
  const now = entry(), { idea } = now, mine = now.runs, real = mine.filter((r) => !r.made_up), known = real.every((r) => r.tries !== null), sum = real.reduce((s, r) => s + (r.tries ?? 0), 0);
  $('ceiling').hidden = false; if (!typedAll) $('most-all').value = all.most ?? '';
  $('left-all').textContent = all.most == null ? 'No ceiling. ' + some(all.tries, 'try', 'tries') + ' on real data so far.' : left(all.tries, all.most); room(); chance(entry());
  const none = !all.ideas.length && !all.runs.length && !all.gone.length;
  $('none').hidden = !none; $('idea').hidden = none; $('choose').hidden = none; if (none) return;
  if (now.key && location.hash.slice(1) !== now.key) history.replaceState(null, '', '#' + now.key); // what is being read stays, also when a newer strategy or idea comes
  const named = (e) => [e.key, e.idea ? e.idea.number + '. ' + e.idea.reason.split('\n')[0].slice(0, 60) : e.name, e.key === now.key], found = list();
  fill($('which'), [['Ideas', found.filter((e) => e.idea).map(named)], ['Runs without an idea', found.filter((e) => !e.idea).map(named)]].filter(([, some_]) => some_.length), ([label, some_]) => { const g = make('optgroup', '', ...some_.map(option)); g.label = label; return g; });
  $('title').textContent = idea ? 'Idea ' + idea.number : now.name;
  $('seen').textContent = idea ? idea.coin + ' at ' + idea.price.toLocaleString('en-US', { maximumFractionDigits: 10 }) + ', ' + clock(idea.time) : '';
  $('reason').textContent = idea ? idea.reason : now.key === 'random-rules' ? 'Made by a program from random building blocks, to compare Claude’s ideas with. They follow no idea.' : mine.some((r) => r.idea !== null) ? 'Your agent named an idea for some of these runs that isn’t among your saved ones.' : 'Your agent didn’t name an idea for these runs, so their tries are counted for none.';
  $('used').textContent = 'Try as often as you like. ' + some(real.length, 'run', 'runs') + ' so far' + (idea ? ', ' + some(idea.tries, 'try', 'tries') + ' counted' + (idea.exams ? ', those of exams too.' : '.') : ', ' + (known ? '' : 'at least ') + some(sum, 'try', 'tries') + '.');
  $('exam').textContent = idea?.exams ? 'Taken ' + (idea.exams === 1 ? 'once' : count(idea.exams) + ' times') + '. Its days and results aren’t shown here.' : 'Closed for now. Nobody looks at these days.';
  $('made').hidden = real.length === mine.length;
  $('norun').textContent = idea || !all.gone.length ? nothing(idea) : 'No run to show.'; $('gone').textContent = gone(all.gone);
  table(mine); way(now); turn += 1; picture(mine);
  $('limit').hidden = !idea; if (!idea) return;
  if (!typed) $('most').value = idea.most ?? '';
  $('left').textContent = left(idea.tries, idea.most) + (idea.made_up ? ' On made-up data: ' + left(idea.made_up, idea.most) : '');
}

/* idea: its number, or 'all' for the ceiling. end: of the names of the parts of that form */
async function limit(idea, most, end) {
  $('refused' + end).textContent = ''; const j = await ask('/api/limit', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ idea, most }) });
  if (j.error) { $('refused' + end).textContent = j.error; return; }
  if (idea === 'all') { all.most = j.most; typedAll = false; } else { all.ideas.find((i) => i.number === idea).most = j.most; typed = false; }
  draw(); backup();
}
for (const [form, end, whose, none] of [['limit-form', '', () => entry().idea.number, 'No limit'], ['ceiling-form', '-all', () => 'all', 'No ceiling']]) {
  $(form).onsubmit = (e) => { e.preventDefault(); if ($('most' + end).value === '') { $('refused' + end).textContent = 'Write a number, or press “' + none + '”.'; return; } limit(whose(), Number($('most' + end).value), end); };
  $('free' + end).onclick = () => limit(whose(), null, end);
}
$('most').oninput = () => { typed = true; history.replaceState(null, '', '#' + entry().key); }; // a new idea must not take this one's place now
$('most-all').oninput = () => { typedAll = true; };
$('which').onchange = (e) => { location.hash = e.target.value; };
for (const b of $('what-if').children) if (b.dataset.tries) b.onclick = () => { adds = adds?.[1] === b.textContent ? null : [Number(b.dataset.tries), b.textContent]; room(); };
$('more-runs').onclick = () => { const next = runs()[listed]; listed += DRAWN; table(runs()); if ($('rest').hidden) lists.get(next.number).firstChild.focus(); };
addEventListener('hashchange', () => { chosen = null; typed = false; listed = DRAWN; ticked = null; value = null; twin = null; lay = null; show('over', false); $('refused').textContent = ''; if (all) draw(); });

let known = '';
/* gone: missing if the app still runs the code from before an update */
async function look() {
  const j = await ask('/api/research'); $('problem').textContent = j.error || '';
  if (!j.error && JSON.stringify(j) !== known) { const first = !all; all = { gone: [], ...j }; draw(); if (first) rise(); known = JSON.stringify(j); } else if (!j.error && (retry || unpaired || j.runs.some((r) => r.state === 'running'))) { turn += 1; picture(runs()); chance(entry()); }
}
for (;;) { await look().catch((e) => { $('problem').textContent = 'This page can’t show everything: ' + e.message; }); await new Promise((r) => setTimeout(r, 10000)); }
