/* The Ideas page (P10.3, P10.22): what each idea claims, beside what its runs said. */
import { $, ask, button, clock, ended, make, say, show } from '/static/page.mjs';
import { KINDS, coins, money } from '/static/runs.mjs';
import { result } from '/static/tries.mjs';
import { lost, next, parts, short, total, where } from '/static/words.mjs';

let ideas = [], runs = null, why = 'Looking for its runs…', kind = 'All', chosen = null, one = null; // one: the idea that is shown. why: there are no runs to show yet, or they can't be had

const seen = (i) => i.coin + ' at ' + i.price.toLocaleString('en-US', { maximumFractionDigits: 10 }) + ', ' + clock(i.time);

function draw() {
  const states = ['All', 'Not tested', 'In practice'].concat(ideas.some((i) => i.exams) ? ['Exam taken'] : []);
  show('tabs', ideas.length); $('tabs').replaceChildren(...states.map((name) => { const b = button('', name + ' ', () => { kind = name; draw(); $('tabs').querySelector('[aria-pressed=true]').focus(); }); b.append(make('span', '', String(name === 'All' ? ideas.length : ideas.filter((i) => where(i) === name).length))); b.setAttribute('aria-pressed', String(name === kind)); return b; }));
  const list = ideas.filter((i) => kind === 'All' || where(i) === kind); one = list.find((i) => i.number === chosen) || list[0] || null;
  show('two', list.length); show('none', !list.length); say('none', ideas.length ? 'No idea is here.' : 'No ideas yet.'); if (!one) return;
  $('rows').replaceChildren(...list.map((i) => {
    const b = button('', '', () => { chosen = i.number; draw(); $('rows').querySelector('[aria-pressed=true]').focus(); }); b.append(make('strong', '', i.number + '. ' + short(i.reason)), make('span', 'soft', seen(i))); b.setAttribute('aria-pressed', String(i === one));
    const th = make('th', '', b); th.scope = 'row';
    return make('tr', '', th, make('td', '', make('span', i.tries ? 'chip on' : 'chip', where(i))), make('td', '', i.tries.toLocaleString('en-US')));
  }));
  say('name', 'Idea ' + one.number); say('seen', seen(one) + ', on ' + { '5s': '5-second', '1m': '1-minute', '5m': '5-minute' }[one.candle] + ' candles');
  claimed();
}
function claimed() {
  const claim = parts(one.reason), mine = (runs ?? []).filter((r) => r.idea === one.number), got = mine.filter(result);
  show('claim', claim); $('claim').replaceChildren(...(claim ?? []).map(([label, said]) => make('div', label === 'Wrong if' ? 'wrong' : '', make('dt', '', label), make('dd', '', said)))); say('reason', claim ? '' : one.reason); // another text than the form's is shown whole
  say('next', next(one)); show('said', mine.length); $('said').replaceChildren(...mine.map((r) => {
    const a = make('a', '', 'Run ' + r.number), end = result(r); a.href = '/backtest#' + r.number;
    return make('li', '', make('span', '', a, ' ' + KINDS[r.kind] + (r.made_up ? ' on made-up data' : '')), make('strong', '', end ? money(end.profit) + ' USDT' : { running: 'Going on now', failed: 'Failed', stopped: 'Stopped' }[r.state] ?? 'No result of its own'), make('span', 'soft', coins(r.pairs) + ', ' + clock(r.time) + (r.honest?.holding == null ? '' : '. Just holding: ' + money(r.honest.holding) + ' USDT')));
  }));
  say('unsaid', !runs ? why : !mine.length && one.tries + one.made_up ? 'The files of its runs aren’t on this PC, so their results can’t be shown.' : got.length ? 'After real costs. A good result on days you know is no proof.' : '');
  show('fits', got.length); say('fits', 'Only you can say if this fits ' + (claim ? '“Wrong if”.' : 'what you wrote.'));
  show('copy', !one.tries); say('copy', 'Copy for my agent');
  $('copy').onclick = async () => {
    const text = 'Read idea ' + one.number + ' in Valain (list_ideas). Write it in the strategy language, tell me the rules in plain words, and wait for my OK. Give idea=' + one.number + ' with every run, so that its tries are counted.';
    try { await navigator.clipboard.writeText(text); say('copy', 'Copied, paste it in Claude Code'); } catch { say('copy', 'The browser doesn’t allow copying'); }
  };
}

const later = ask('/api/research'), j = await ask('/api/ideas'); // the runs take longer, and the ideas don't wait for them
if (j.error) say('problem', j.error);
else {
  ideas = j.ideas.reverse(); draw(); say('total', total(j)); say('problem', lost(j));
  const told = await later; if (told.error) why = 'Its runs can’t be shown: ' + ended(told.error); else runs = told.runs; if (one) claimed();
}
