/* On every page: an orange line as long as the record has no good copy, and a link to the Backup page.
   On that page: the folder and the last copy (P10.4). */
import { alarm } from '/static/words.mjs';

const $ = (id) => document.getElementById(id), make = (tag, cls, ...inside) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...inside); return e; };
const time = (t) => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) + ', ' + new Date(t).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
const note = make('p', 'box note'), link = make('a', '', 'Backup'); note.setAttribute('role', 'status'); link.href = '/backup';
document.querySelector('header').after(note); note.hidden = true; document.querySelector('.foot .end').append(' ', link);

function show(s) {
  const said = alarm(s), here = !$('form'), good = s.logs.map((l) => l.time).sort().pop();
  note.replaceChildren(said, ' ', ...(here ? [Object.assign(make('a', '', s.folder ? 'See why' : 'Choose a folder'), { href: '/backup' })] : s.problems.map((p) => make('span', '', p + ' '))));
  note.hidden = !said; link.textContent = said || !good ? 'Backup' : 'Backup: ' + time(good);
  if (here) return;
  $('folder').value ||= s.folder;
  $('when').textContent = !s.folder ? 'None yet.' : 'In “valain-backup” in ' + s.folder + '.' + (s.logs.length ? '' : ' Nothing was copied yet.') + (s.waits ? ' The results wait until the run that goes on now has ended.' : '') + (s.same_drive ? ' This is the same drive as the project. If it breaks, both are gone, unless a cloud program copies this folder.' : '');
  $('when').className = s.same_drive ? 'warn' : 'soft';
  $('logs').replaceChildren(...s.logs.flatMap((l) => [make('dt', '', l.name + ', ' + l.entries.toLocaleString('en-US') + (l.head ? ' line' : l.name === 'limits.json' ? ' limit' : ' file') + (l.entries === 1 ? '' : 's')), make('dd', 'soft', 'Copied ' + time(l.time) + '.' + (l.head && ' Last hash ' + l.head))]));
}
/* A copy that takes long is asked for again. */
export async function look() { try { const s = await (await fetch('/api/backup')).json(); show(s); if (s.busy) setTimeout(look, 5000); } catch { /* the app is closed: the page itself says so */ } }
if ($('form')) $('form').onsubmit = async (e) => {
  e.preventDefault(); $('refused').textContent = ''; $('use').disabled = true; $('done').textContent = 'Copying…';
  try {
    const r = await fetch('/api/backup', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ folder: $('folder').value }) });
    const j = await r.json(); if (r.ok) { show(j); $('done').textContent = alarm(j) || 'Copied.'; if (j.busy) setTimeout(look, 5000); } else $('refused').textContent = j.error;
  } catch { $('refused').textContent = 'The Valain app doesn’t answer. Is its window still open?'; }
  if ($('refused').textContent) $('done').textContent = '';
  $('use').disabled = false; $('use').focus();
};
look();
