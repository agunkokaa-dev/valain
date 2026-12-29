/* The chat beside the rules (P10.28). It is closed until Valain has tested that Claude Code can do nothing here but talk and hand rules in. All that is said goes in as text only. */
import { $, ask, make, say, show } from '/static/page.mjs';

/* What a closed chat says, and what its button does. told: the answer of the app. auto: it is done without a press, because the human agreed to it once */
export function door(told) {
  const v = told.version ? 'Claude Code ' + told.version : 'Claude Code';
  if (told.why === 'missing') return { text: 'Claude Code isn’t on this PC, or Valain can’t find it. Everything else here works without it. To chat, install it, type claude in a terminal, sign in there with your plan, and look again.', button: 'Look again' };
  if (told.why === 'untested') return { text: 'First Valain tests if ' + v + ' is locked in here. It is told to open a file, use the web, start a run and take an exam, and must fail at all of it. That takes about ten seconds, needs no login and uses nothing of your plan.', button: 'Test the locks', does: 'test' };
  if (told.why === 'changed') return { text: 'Claude Code or Valain was updated, so the locks of ' + v + ' are tested again.', button: 'Test the locks', does: 'test', auto: true };
  if (told.why === 'testing') return { text: 'Testing the locks of ' + v + '…', button: '' };
  if (told.why === 'failed') return { text: told.error || 'The chat stays closed, because a lock of ' + v + ' didn’t hold. Everything else here works without it.', button: 'Test again', does: 'test' };
  return null;
}
const NAMES = { you: 'You', agent: 'Agent', app: 'Valain' };
let idea = null, told = null, timer = null, shown = [], trying = false; // shown: the lines that stand there

function draw() {
  const shut = door(told), busy = told.busy || Boolean(told.elsewhere); show('closed', shut); for (const id of ['talk', 'write']) show(id, !shut); show('doing', !shut && busy); show('halt', told.busy);
  if (shut) { say('closed-said', shut.text); show('test', shut.button); say('test', shut.button); $('checks').replaceChildren(...(told.why === 'failed' ? told.checks : []).map((c) => make('li', c.good ? 'good' : 'bad', (c.good ? 'Held: ' : 'Didn’t hold: ') + c.what + (c.found ? ' (' + c.found + ')' : '')))); }
  show('anew', !shut && told.lines.length && !busy); $('send').disabled = busy; say('doing-said', told.busy ? told.doing + '…' : told.elsewhere ? 'It is answering about idea ' + told.elsewhere + '.' : told.elsewhere === 0 ? 'It is answering in another chat.' : '');
  if (shut) return; const all = [idea, ...told.lines].map((l) => JSON.stringify(l)), same = shown.length > 0 && shown.every((l, i) => l === all[i]), more = same && shown.length > 1; if (same && all.length === shown.length) return;
  const line = (l) => make('p', l.by, make('strong', '', NAMES[l.by] ?? l.by), ' ', make('span', '', l.text)), at = shown.length - 1; shown = all;
  /* Only what is new goes in, so that a screen reader doesn't read all of it again */
  if (more) $('talk').append(...told.lines.slice(at).map(line)); else $('talk').replaceChildren(...(told.lines.length ? told.lines.map(line) : [make('p', 'app', idea ? 'Ask it to write the rules of idea ' + idea + ', or what a result means.' : 'Choose an idea, and ask it to write the rules. Or ask what a result means.')])); $('talk').scrollTop = $('talk').scrollHeight;
}
async function look() {
  clearTimeout(timer); const of = idea, j = await ask('/api/chat/' + of); if (of !== idea) return;
  if (j.lines) { told = j; draw(); say('agent-problem', ''); const d = door(told); if (d?.auto) { await tell(d.does); return; } } else say('agent-problem', j.error);
  if (!told || told.busy || told.elsewhere !== null || told.why === 'testing' || !j.lines) timer = setTimeout(look, 1000);
}
async function tell(what, body) {
  if (trying) return false; trying = true; const j = await ask('/api/chat/' + idea + '/' + what, { method: 'POST', ...(body ? { body: JSON.stringify(body) } : {}) }); trying = false;
  if (j.lines) { told = j; draw(); say('agent-problem', ''); clearTimeout(timer); timer = setTimeout(look, 500); } else say('agent-problem', j.error); return Boolean(j.lines);
}
async function send() { const text = $('message').value.trim(); if (!text || $('send').disabled) return; if (await tell('send', { text })) $('message').value = ''; }

/* The chat about this idea, 0 for none. Called again when another one is chosen */
export function chat(number) { if (number === idea) return; idea = number; look(); }
/* Begins a message for the human, if the chat is open */
export function write(text) { if (!told || door(told)) return; $('message').value = text; $('message').focus(); }

$('test').onclick = () => { const d = told && door(told); if (d?.does) tell(d.does); else look(); };
$('send').onclick = send; $('message').onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } };
$('halt').onclick = () => tell('stop'); $('anew').onclick = () => tell('anew');
