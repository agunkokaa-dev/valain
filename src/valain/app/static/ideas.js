/* The Ideas page (P10.3, P10.22): what each idea claims, beside what its runs said. */
import { $, ask, button, clock, ended, make, say, show } from '/static/page.mjs';
import { rise } from '/static/motion.mjs';
import { KINDS, coins, money } from '/static/runs.mjs';
import { gone, nothing, result } from '/static/tries.mjs';
import { lost, next, parts, short, total, where } from '/static/words.mjs';

const asked = () => Number(/^#\d{1,9}$/.test(location.hash) && location.hash.slice(1)) || null;
let ideas = [], runs = null, missing = [], why = 'Looking for its runs…', kind = 'All', chosen = asked(), one = null; // one: the idea that is shown. missing: runs without a file. why: there are no runs to show yet, or they can't be had

const seen = (i) => i.coin + ' at ' + i.price.toLocaleString('en-US', { maximumFractionDigits: 10 }) + ', ' + clock(i.time);

function draw() {
  const states = ['All', 'Not tested', 'In practice'].concat(ideas.some((i) => i.exams) ? ['Exam taken'] : []);
  show('tabs', ideas.length); $('tabs').replaceChildren(...states.map((name) => { const b = button('', name + ' ', () => { kind = name; draw(); $('tabs').querySelector('[aria-pressed=true]').focus(); }); b.append(make('span', '', String(name === 'All' ? ideas.length : ideas.filter((i) => where(i) === name).length))); b.setAttribute('aria-pressed', String(name === kind)); return b; }));
  const list = ideas.filter((i) => kind === 'All' || where(i) === kind); one = list.find((i) => i.number === chosen) || list[0] || null;
  show('two', list.length); show('none', !list.length); say('none', ideas.length ? 'No idea is here.' : 'No ideas yet.'); if (!one) return;
  $('rows').replaceChildren(...list.map((i) => {
    const b = button('', '', () => { chosen = i.number; history.replaceState(null, '', '#' + chosen); draw(); $('rows').querySelector('[aria-pressed=true]').focus(); }); b.append(make('strong', '', i.number + '. ' + short(i.reason)), make('span', 'soft', seen(i))); b.setAttribute('aria-pressed', String(i === one));
    const th = make('th', '', b); th.scope = 'row';
    return make('tr', '', th, make('td', '', make('span', i.tries ? 'chip on' : 'chip', where(i))), make('td', '', i.tries.toLocaleString('en-US')));
  }));
  say('name', 'Idea ' + one.number); say('seen', seen(one) + ', on ' + { '5s': '5-second', '1m': '1-minute', '5m': '5-minute' }[one.candle] + ' candles');
  say('copy', 'Copy for my agent'); $('work').href = '/work#idea-' + one.number; claimed();
}
function claimed() {
  const claim = parts(one.reason), mine = (runs ?? []).filter((r) => r.idea === one.number), got = mine.filter((r) => !r.made_up && result(r)?.trades), used = one.tries + one.made_up + one.exams;
  show('claim', claim); $('claim').replaceChildren(...(claim ?? []).map(([label, said]) => make('div', label === 'Wrong if' ? 'wrong' : '', make('dt', '', label), make('dd', '', said)))); say('reason', claim ? '' : one.reason); // another text than the form's is shown whole
  say('next', next(one, runs && !mine.length)); show('said', mine.length); $('said').replaceChildren(...mine.map((r) => {
    const a = make('a', '', 'Run ' + r.number), end = result(r); a.href = '/backtest#' + r.number;
    return make('li', '', make('span', '', a, ' ' + KINDS[r.kind] + (r.made_up ? ' on made-up data' : '')), make('strong', '', end ? (end.trades ? money(end.profit) + ' USDT' : 'No trades') : { running: 'Going on now', failed: 'Failed', stopped: 'Stopped' }[r.state] ?? 'No result of its own'), make('span', 'soft', coins(r.pairs) + ', ' + clock(r.time) + (r.honest?.holding == null ? '' : '. Just holding: ' + money(r.honest.holding) + ' USDT')), ...(r.reason ? [make('span', 'soft', r.reason)] : []));
  }));
  say('unsaid', !runs ? why : !mine.length && used ? nothing(one) : got.length ? 'After real costs. A good result on days you know is no proof.' : '');
  say('gone', gone(missing)); show('fits', got.length); say('fits', 'Only you can say if this fits ' + (claim ? '“Wrong if”.' : 'what you wrote.'));
  show('copy', !one.tries && !one.exams);
  $('copy').onclick = async () => {
    const of = one, tell = (text) => { if (of === one) say('copy', text); };
    const text = 'Read idea ' + one.number + ' in Valain (list_ideas). Write it in the strategy language, tell me the rules in plain words, and wait for my OK. Give idea=' + one.number + ' with every run, so that its tries are counted.';
    try { await navigator.clipboard.writeText(text); tell('Copied, paste it in Claude Code'); } catch { tell('The browser doesn’t allow copying'); }
  };
}

addEventListener('hashchange', () => { chosen = asked(); kind = 'All'; if (ideas.length) draw(); });
const later = ask('/api/research'), j = await ask('/api/ideas'); // the ideas don't wait for the runs
if (j.error) say('problem', j.error);
else {
  ideas = j.ideas.reverse(); draw(); rise(); say('total', total(j)); say('problem', lost(j));
  const told = await later; if (told.error) why = 'Its runs can’t be shown: ' + ended(told.error); else { runs = told.runs; missing = told.gone ?? []; } if (one) claimed();
}
