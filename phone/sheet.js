// What comes up from below over a page: a menu, a question or a word. The phone's own way back closes it.
import { app } from './app.js';
import { el, fill, goOnFrom, icon, whereNow } from './parts.js';

/** closed: called when it's put away. `node` goes on the page. */
export function sheet(closed = () => {}) {
  const typing = is => e => { if (e.target.matches('input:not([type=checkbox]), textarea')) document.body.classList.toggle('typing', is); };
  const node = el('div.sheet.up', { hidden: true, role: 'dialog', onfocusin: typing(true), onfocusout: typing(false) });
  let before = null;                                   // what was in focus when it came up
  function close() {
    if (node.hidden) return;
    const inside = node.contains(document.activeElement);
    app.notOver();
    node.hidden = true;
    document.body.classList.remove('typing');
    if (inside && before?.isConnected) goOnFrom(before);
    closed();
  }
  /** Have it show this, under a title. */
  function open(title, ...inside) {
    const head = typeof title === 'string' ? el('h2', {}, title) : title;
    node.setAttribute('aria-label', head.textContent);
    if (node.hidden) before = whereNow();
    fill(node, el('div.r-head', {}, head, el('button.icon', { 'aria-label': 'Close', onclick: close }, icon('close'))), inside);
    if (node.hidden) app.over(close);
    node.hidden = false;
    node.scrollTop = 0;
    goOnFrom(head);
  }
  return { node, open, close };
}

/** Things to do, one under the other: [[what it says, what it does, its picture], …]. */
export const menu = its => el('ul.list.menu', {}, its.filter(Boolean).map(([says, does, pic]) => el('li', {}, el('button.places', { onclick: does }, icon(pic), el('span', {}, says)))));

/** One line to be typed, and what's done with it: does(text) when it's to be done. */
export function line({ label, value = '', button, does, may = text => !!text, ...more }) {
  const field = el('input', { type: 'text', autocomplete: 'off', maxlength: 200, ...more }), go = el('button.primary', { type: 'submit' }, button), said = el('p.small.wrong', { role: 'status' });
  field.value = value;
  return el('form.field', { onsubmit: async e => {
    e.preventDefault();
    const text = field.value.trim();
    if (go.disabled || !may(text)) return;
    go.disabled = true;
    try { await does(text); } catch (x) { fill(said, x.message.replace(/^.*?(NameProblem|LookupError): /, '')); }
    go.disabled = false;
  } }, el('label', {}, label, field), said, el('div.row', {}, go));
}
