// The Android app (the folder `android`): Chrome shows this same page in it, without its own bars, and it adds what a page can't do, a
// reminder when cards are due and a widget. The two talk through a port that Chrome opens when the page has loaded. The page says how
// many cards there'll be on the coming days, as the Android side can't see them, and that says how the reminders stand. Turning them on
// is a link that Android opens, so that it can ask whether it may.
import { app } from './app.js';
import { el, fill, kept } from './parts.js';
import { ask } from './python.js';

const PACKAGE = 'org.languagescriptorium.app';
let port = null, its = null, sent = '';                // how the reminders stand: { on, at: "18:00", allowed }, or nothing without that app

/** Whether the page is in the Android app. */
export const inAndroid = () => !!port;
const link = (what, more = {}) => `intent://${what}?${new URLSearchParams(more)}#Intent;scheme=scriptorium;package=${PACKAGE};end`;

addEventListener('message', ({ source, ports: [its_] }) => {
  if (!its_ || source) return;                         // (it has a source if it's from another page)
  port = its_;
  sent = '';
  port.onmessage = ({ data }) => {
    try { its = JSON.parse(data).reminders ?? its; } catch { return; }
    if (its) kept.set('remind', its.at);
    app.reminded();
    tellAhead();
  };
  tellAhead();
  app.reminded();
});

/** Tell the Android side how many cards there'll be, if that has changed. */
export async function tellAhead() {
  if (!port || !app.ready) return;
  const due = await ask('ahead', { at: its?.at ?? kept.get('remind', '18:00') }), says = JSON.stringify({ due });
  // (the first number is for now, and the time beside it is always another)
  const same = JSON.stringify([due.map(([, n]) => n), its?.at]);
  if (same === sent) return;
  sent = same;
  port?.postMessage(says);
}

export function reminders() {
  const body = el('div.step');
  function draw() {
    if (!port) { fill(body, el('p.lead', {}, 'Reminders need the Android app. In a browser there’s nothing that could remind you while it’s closed.')); return; }
    const at = el('input', { type: 'time', id: 'r-at', value: its?.at ?? kept.get('remind', '18:00'), required: true });
    const on = el('a.button.primary', {}), mark = () => {
      const time = at.value || '18:00';
      on.href = link('remind', { on: 1, at: time });
      on.textContent = !its?.on ? `Remind me at ${time}` : `Change it to ${time}`;
      on.hidden = !!its?.on && its.allowed && its.at === time;
    };
    at.addEventListener('input', mark);
    mark();
    fill(body, el('p.lead', {}, 'A notification once a day, if cards are due then. Your phone plans it by itself, so nothing about you goes anywhere for it, and it comes without internet too.'),
      its?.on && its.allowed && el('p.note', {}, `It’s on: every day at ${its.at}, if cards are due.`),
      its?.on && !its.allowed && el('p.note.wrong', {}, 'Android doesn’t let the app show notifications. Allow them in its settings, and it’s on. ', el('a', { href: link('settings') }, 'Open the settings')),
      el('div.field', {}, el('label', { for: 'r-at' }, 'When'), at), el('div.row', {}, on, its?.on && el('a.button', { href: link('remind', { on: 0, at: its.at }) }, 'Turn it off')),
      el('p.small', {}, 'It can come some minutes later, as Android puts such things off to save the battery. What you’ve reviewed on your computer it learns when you open the app. After a month without opening it, it stops.'),
      el('section', {}, el('h2', {}, 'On the home screen'), el('p.small', {}, 'There’s a widget too, with the number of cards due: hold a free place on your home screen, and look for Scriptorium among the widgets.')));
  }
  draw();
  return { title: 'Reminders', page: [app.top('Reminders'), body], again: draw };
}
