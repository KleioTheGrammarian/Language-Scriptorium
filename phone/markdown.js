// A note's text as a page shows it, or a box of a graph: the blocks that scriptorium/phone/notes.py has made of the Markdown.
import { el } from './parts.js';
import { shine, under } from './words.js';

const STYLES = { b: 'strong', i: 'em', s: 's', h: 'mark', c: 'code' }, SIDES = { left: null, right: 'right', center: 'center' };
const HEADS = { 1: 'h2', 2: 'h3' };

/** on: what's done when something in it is tapped: { link(to), tick(line), word(form) }; what's left out can't be. */
export function drawn(blocks, on = {}) {
  return blocks.map(b => {
    const its = block(b, on);
    its.dataset.n = b.n;
    if (b.gap) its.classList.add('m-gap');
    if (b.quote) { its.classList.add('m-quote'); its.style.setProperty('--quote', b.quote); }
    if (b.deep) its.style.setProperty('--deep', b.deep);
    return its;
  });
}

function block(b, on) {
  const inside = text(b.in, on);
  if (b.k === 'head') return el(`${HEADS[b.level] ?? 'h4'}.m-h`, {}, inside);
  if (b.k === 'rule') return el('hr');
  if (b.k === 'code') return el('pre.m-code', {}, inside);
  if (b.k === 'front') return el('p.m-front', {}, inside);
  if (b.k === 'foot') return el('p.m-foot', {}, b.label && el('sup', {}, b.label), ' ', inside);
  if (b.k === 'table') {
    const [head, ...rows] = b.rows, cells = (what, row) => row.map((c, i) => el(what, { 'data-side': SIDES[b.sides[i]] }, text(c, on)));
    return el('div.many', {}, el('table.m-table', {}, el('thead', {}, el('tr', {}, cells('th', head))), el('tbody', {}, rows.map(r => el('tr', {}, cells('td', r))))));
  }
  if (b.label) return el('p.m-call', { 'data-kind': b.label }, inside);
  if (!b.mark) return el('p.m-p', {}, inside);
  const done = b.mark === '☑', box = done || b.mark === '☐';
  return el(`p.m-p.m-item${done ? '.m-done' : ''}`, {}, box ? el('input', { type: 'checkbox', checked: done, disabled: !on.tick, 'aria-label': words(b.in), onchange: () => on.tick(b.n) })
    : el('span.m-mark', {}, b.mark), el('span', {}, inside));
}

/** Its words alone. */
export const words = its => its.map(r => r.to ? words(r.in) : r.t).join('');

const text = (its, on) => its.map(r => r.to ? link(r, on) : styled(r));

function styled(r) {
  let its = r.lang ? el(`span${r.lang === 'la' ? '.m-la' : ''}`, { lang: r.lang }, r.t) : r.t;
  for (const s of r.s ?? '') its = el(STYLES[s], {}, its);
  return its;
}

/** A link: a place in the app, or on the web, that opens beside it. One that leads nowhere looks so. A picture is itself. */
function link({ to, in: its }, on) {
  const inside = its.map(styled);
  if (to.k === 'image') return el(`span.m-picture${to.no ? '.m-no' : ''}`, { 'data-picture': to.path }, to.path ? null : to.t.includes('://') ? to.t : `The picture ${to.t} isn’t here.`);
  if (to.k === 'foot') return el('sup.m-ref', {}, to.t);
  if (to.k === 'web') return /^(https?|mailto):/i.test(to.t) && on.link ? el('a', { href: to.t, target: '_blank', rel: 'noopener noreferrer' }, inside) : el('span.m-no', {}, inside);
  if (to.no && to.k !== 'note' || !on.link) return el(`span.${to.no ? 'm-no' : to.k === 'tag' ? 'm-tag' : 'm-link'}`, {}, inside);
  return el(`a.m-link${to.no ? '.m-no' : ''}${to.k === 'tag' ? '.m-tag' : ''}`, { href: '#', onclick: e => { e.preventDefault(); e.stopPropagation(); on.link(to); } }, inside);
}

/** Put the pictures in, once there's a way to read them: read(path) gives what's in a file. */
export async function pictured(box, read) {
  for (const at of box.querySelectorAll('[data-picture]')) {
    const { picture } = at.dataset;
    delete at.dataset.picture;
    try {
      const its = URL.createObjectURL(new Blob([await read(picture)])), img = el('img', { alt: picture.split('/').at(-1), src: its });
      img.onload = img.onerror = () => URL.revokeObjectURL(its);
      at.replaceChildren(img);
    } catch { at.textContent = `The picture ${picture.split('/').at(-1)} can’t be shown.`; }
  }
}

/** The Greek or Latin word that was tapped, if one was. */
export function wordAt(e) {
  if (!getSelection().isCollapsed || e.target.closest('a, input, button')) return '';
  const its = under(e.clientX, e.clientY);
  if (!its || its.text.length < 2) return '';
  shine(its.range);
  return its.text;
}
