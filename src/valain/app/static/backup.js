/* On every page: an orange line as long as the record has no good copy, and a link to the Backup page.
   On that page: the folder and the last copy (P10.4). */
const $ = (id) => document.getElementById(id), make = (tag, cls, ...inside) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...inside); return e; };
const time = (t) => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) + ', ' + new Date(t).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
const note = make('p', 'box note'), link = make('a', '', 'Backup'); note.setAttribute('role', 'status'); link.href = '/backup';
document.querySelector('header').after(note); note.hidden = true; document.querySelector('.foot .end').append(' ', link);

function show(s) {
  const bad = !s.folder || s.problems.length > 0, here = !$('form');
  note.replaceChildren(...(s.problems.length ? ['The last backup failed. '] : ['No backup yet: your record exists only on this PC. ']), ...(here ? [Object.assign(make('a', '', s.problems.length ? 'See why' : 'Choose a folder'), { href: '/backup' })] : s.problems.map((p) => make('span', '', p + '. '))));
  note.hidden = !bad; link.textContent = bad ? 'Backup' : 'Backup: ' + time(s.time);
  if (here) return;
  $('folder').value ||= s.folder;
  $('when').textContent = !s.folder ? 'None yet.' : time(s.time) + ', in ' + s.folder + '.' + (s.same_drive ? ' This is the same drive as the project. If it breaks, both are gone.' : '');
  $('when').className = s.same_drive ? 'warn' : 'soft';
  $('logs').replaceChildren(...s.logs.flatMap((l) => [make('dt', '', l.name + ', ' + l.entries.toLocaleString('en-US') + (l.entries === 1 ? ' line' : ' lines')), make('dd', 'soft', 'Last hash ' + l.head)]));
}
/* Waits for a copy that is still running. */
export async function look() { try { show(await (await fetch('/api/backup')).json()); } catch { /* the app is closed: the page itself says so */ } }
if ($('form')) $('form').onsubmit = async (e) => {
  e.preventDefault(); $('refused').textContent = ''; $('use').disabled = true;
  try {
    const r = await fetch('/api/backup', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ folder: $('folder').value }) });
    const j = await r.json(); if (r.ok) show(j); else $('refused').textContent = j.error;
  } catch { $('refused').textContent = 'The Valain app doesn’t answer. Is its window still open?'; }
  $('use').disabled = false;
};
look();
