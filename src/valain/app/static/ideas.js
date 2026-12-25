/* The Ideas page (P10.3): what was saved, and how often the record says each idea was tried. */
import { lost, next, short, total, where } from '/static/words.mjs';

const $ = (id) => document.getElementById(id), STEPS = ['Idea', 'Rules', 'Practice', 'Review', 'New days', 'Answer'];
let ideas = [], show = 'All', chosen = null;

const seen = (i) => i.coin + ' at ' + i.price.toLocaleString('en-US', { maximumFractionDigits: 10 }) + ', ' + new Date(i.time).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) + ', ' + new Date(i.time).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
/* Text goes in as text only, never as HTML. */
const make = (tag, cls, ...inside) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...inside); return e; };

function draw() {
  const states = ['All', 'Not tested', 'In practice'].concat(ideas.some((i) => i.exams) ? ['Exam taken'] : []);
  $('tabs').replaceChildren(...states.map((name) => { const b = make('button', '', name + ' ', make('span', '', String(name === 'All' ? ideas.length : ideas.filter((i) => where(i) === name).length))); b.type = 'button'; b.setAttribute('aria-pressed', String(name === show)); b.onclick = () => { show = name; draw(); $('tabs').querySelector('[aria-pressed=true]').focus(); }; return b; }));
  const list = ideas.filter((i) => show === 'All' || where(i) === show), one = list.find((i) => i.number === chosen) || list[0];
  $('two').hidden = !list.length; $('none').hidden = list.length > 0;
  $('none').textContent = ideas.length ? 'No idea is here.' : 'No ideas yet. Watch the live market, and write down why something should work.';
  if (!one) return;
  $('rows').replaceChildren(...list.map((i) => {
    const b = make('button', '', make('strong', '', i.number + '. ' + short(i.reason)), make('span', 'soft', seen(i))); b.type = 'button'; b.setAttribute('aria-pressed', String(i === one)); b.onclick = () => { chosen = i.number; draw(); $('rows').querySelector('[aria-pressed=true]').focus(); };
    const th = make('th', '', b); th.scope = 'row';
    return make('tr', '', th, make('td', '', make('span', i.tries ? 'chip on' : 'chip', where(i))), make('td', '', i.tries.toLocaleString('en-US')));
  }));
  $('name').textContent = 'Idea ' + one.number; $('seen').textContent = seen(one) + ', on ' + { '5s': '5-second', '1m': '1-minute', '5m': '5-minute' }[one.candle] + ' candles'; $('reason').textContent = one.reason;
  $('path').replaceChildren(...STEPS.map((s, k) => k < (one.tries ? 3 : 1) ? make('li', 'done', s, make('span', 'unseen', ', done')) : make('li', '', s)));
  $('next').textContent = next(one);
  $('copy').hidden = one.tries > 0; $('copy').textContent = 'Copy for my agent';
  $('copy').onclick = async () => {
    const text = 'Read idea ' + one.number + ' in Valain (list_ideas). Write it in the strategy language, tell me the rules in plain words, and wait for my OK. Give idea=' + one.number + ' with every run, so that its tries are counted.';
    try { await navigator.clipboard.writeText(text); $('copy').textContent = 'Copied, paste it in Claude Code'; } catch { $('copy').textContent = 'The browser doesn’t allow copying'; }
  };
}

let r, j; try { r = await fetch('/api/ideas'); j = await r.json(); } catch { j = { error: 'The Valain app doesn’t answer. Is its window still open?' }; }
if (j.error) $('problem').textContent = j.error;
else {
  ideas = j.ideas.reverse(); draw();
  $('total').textContent = total(j); $('problem').textContent = lost(j);
}
