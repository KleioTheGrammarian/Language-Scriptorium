// A graph of your notes: looked at, gone about in with a finger or two, and tapped; and simple things put on it. What's on it, and how the
// lines go, is worked out in Python (scriptorium/phone/graphs.py), in the units of the computer's: one is a pixel when nothing is zoomed.
import { app } from './app.js';
import { doing } from './cards.js';
import { greekRow } from './greek.js';
import { drawn, pictured, wordAt, words } from './markdown.js';
import { aWord, changes, go, read } from './notes.js';
import { el, fill, icon, kept, named } from './parts.js';
import { ask } from './python.js';
import { line, menu, sheet } from './sheet.js';

const LETTER = 14.67, FAR = 6;                         // how large letters are, and how many pixels high they must be to be shown
const NEAREST = 4, STILL = 8, TWICE = 320;             // how far in it zooms; pixels a finger may move in a tap; milliseconds between two taps
const HEAD = 30, KEEPS = 30;                           // the height of a box's title; views of graphs that are remembered
const WORD = /[\p{L}\p{N}\u0300-\u036f]+(?:[’'ʼ-][\p{L}\p{N}\u0300-\u036f]+)*[’ʼ]?/gu;
const NS = 'http://www.w3.org/2000/svg';
const svg = (what, its = {}, ...inside) => {
  const node = document.createElementNS(NS, what);
  for (const [k, v] of Object.entries(its)) if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v);
  node.append(...inside.filter(Boolean));
  return node;
};
/** One of the format's six colours, or a colour of its own; nothing if it has none. */
const colour = c => /^[1-6]$/.test(c) ? `var(--g${c})` : /^#[0-9a-f]{6}$/i.test(c) ? c : null;
const curve = c => `M${c[0]} ${c[1]}C${c.slice(2).join(' ')}`;

export function graph(state) {
  const { path } = state, name = path.split('/').at(-1).replace(/\.canvas$/i, '');
  const frames = el('div'), lines = svg('svg', { class: 'g-lines', 'aria-hidden': 'true' }), labels = el('div'), boxes = el('div'), ink = svg('svg', { class: 'g-ink', 'aria-hidden': 'true' });       // (a line is found from the boxes at its ends)
  const over = svg('svg', { class: 'g-lines g-over', 'aria-hidden': 'true' }), upper = el('div');  // (lines from a word begin in a box, so they lie over the boxes, with their labels)
  const world = el('div.g-world', {}, frames, lines, labels, boxes, over, upper, ink), told = el('div.g-told', { role: 'status' });
  const view = el('div.g-view', { onpointerdown: down, onpointermove: move, onpointerup: up, onpointercancel: up, onwheel: wheel, onkeydown: key, role: 'group', 'aria-label': 'The graph',
    // (a screen reader presses a box without a finger being anywhere; and what's in focus is brought into view)
    onclick: e => { const id = e.target.closest('[data-id]')?.dataset.id; if (!e.detail && id && performance.now() - tapped.t > 700) tap({ id }); },
    onfocusin: e => { const n = cam && nodes.get(e.target.dataset.id); if (n && e.target.matches(':focus-visible')) show(n); } }, world);
  const box = sheet(() => choose(null)), back = el('button.icon', { 'aria-label': 'Undo', disabled: true, onclick: () => change('graph_undo', {}, true) }, icon('undo'));
  let nodes = new Map(), edges = new Map(), cam = null, chosen = null, carried = null, joins = null, its = null, near = [0, 0];

  // -------------------------------------------------------------- where somebody is looking
  /** Put the plane where it's seen from. cam: the place of the plane in the view's corner, and how large it is. */
  function look() {
    world.style.transform = `scale(${cam.k}) translate(${-cam.x}px, ${-cam.y}px)`;
    if (world.dataset.k === String(cam.k)) return;
    world.dataset.k = cam.k;
    world.style.setProperty('--k', cam.k);
    for (const [, n] of nodes) far(n);
    for (const [, e] of edges) if (e.label) e.label.hidden = 12 * cam.k * e.scale < 5;
  }
  /** From so far that its letters couldn't be read, a box shows only what it's called, as large as it can be read. */
  function far(n) {
    const is = LETTER * cam.k * n.scale < FAR;
    n.node.classList.toggle('far', is);
    if (is && n.name) n.name.style.setProperty('-webkit-line-clamp', Math.max(1, Math.floor(n.h * cam.k / 15)));
  }
  const plane = (x, y) => { const r = view.getBoundingClientRect(); return [cam.x + (x - r.left) / cam.k, cam.y + (y - r.top) / cam.k]; };
  /** The part of the view that nothing lies over. */
  const seen = () => ({ w: view.clientWidth, h: view.clientHeight - (box.node.hidden ? 0 : Math.max(0, view.getBoundingClientRect().bottom - box.node.getBoundingClientRect().top)) });
  const middle = () => { const { w, h } = seen(); return [cam.x + w / 2 / cam.k, cam.y + h / 2 / cam.k]; };
  const remember = () => { const all = kept.get('graph-views', []).filter(v => v[0] !== path); kept.set('graph-views', [[path, cam.x, cam.y, cam.k], ...all].slice(0, KEEPS)); };

  let going = 0;
  /** Go to another place, not at once. */
  function goTo(to, slow = !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    cancelAnimationFrame(going);
    if (!slow || !cam) { cam = to; look(); remember(); return; }
    const from = { ...cam }, began = performance.now(), { w, h } = seen(), mid = c => [c.x + w / 2 / c.k, c.y + h / 2 / c.k], [ax, ay] = mid(from), [bx, by] = mid(to);
    const step = t => {
      const f = Math.min(1, (t - began) / 260), e = f * (2 - f), k = from.k * (to.k / from.k) ** e;
      cam = f === 1 ? to : { k, x: ax + (bx - ax) * e - w / 2 / k, y: ay + (by - ay) * e - h / 2 / k };
      look();
      if (f < 1) going = requestAnimationFrame(step); else remember();
    };
    going = requestAnimationFrame(step);
  }
  /** Where to look from to have all of this in view: [left, top, right, bottom]. */
  function around([a, b, c, d], most = 1) {
    const { w, h } = seen(), k = Math.min(most, (w - 24) / Math.max(1, c - a), (h - 24) / Math.max(1, d - b));
    return { k, x: (a + c) / 2 - w / 2 / k, y: (b + d) / 2 - h / 2 / k };
  }
  const placeOf = n => [n.x, n.y - (n.kind === 'frame' ? 30 * n.scale : 0), n.x + n.w, n.y + n.h];
  function whole() {
    const all = [...nodes.values()].map(placeOf), g = its?.ink.filter(s => !s.pad).map(s => [s.x - 20, s.y - 20, s.x + 20, s.y + 20]) ?? [], every = [...all, ...g];
    return every.length ? around(every.reduce((p, q) => [Math.min(p[0], q[0]), Math.min(p[1], q[1]), Math.max(p[2], q[2]), Math.max(p[3], q[3])])) : { k: 1, x: -view.clientWidth / 2, y: -view.clientHeight / 2 };
  }
  /** Have a box in view, over what has come up from below. */
  function show(n) {
    const { w, h } = seen(), [a, b, c, d] = placeOf(n), wide = (c - a) * cam.k, high = (d - b) * cam.k;
    if (wide > w || high > h) { if ((c - cam.x) * cam.k < 60 || (a - cam.x) * cam.k > w - 60 || (d - cam.y) * cam.k < 40 || (b - cam.y) * cam.k > h - 40) goTo(around([a, b, c, d], cam.k)); return; }
    const x = Math.max(c - w / cam.k + 8 / cam.k, Math.min(a - 8 / cam.k, cam.x)), y = Math.max(d - h / cam.k + 8 / cam.k, Math.min(b - 8 / cam.k, cam.y));
    if (x !== cam.x || y !== cam.y) goTo({ k: cam.k, x, y });
  }

  // -------------------------------------------------------------- what's drawn
  const watching = new IntersectionObserver(all => { for (const x of all) if (x.isIntersecting) { watching.unobserve(x.target); arrived(x.target); } }, { root: view, rootMargin: '200px' });
  /** A box has come into view: its pictures are read, and it says if there's more in it than can be seen. */
  function arrived(node) {
    fit(node);
    pictured(node, read);
  }
  /** What just doesn't fit in its box, as the phone's letters are wider than the computer's, is made a little smaller. */
  function fit(node) {
    const inside = node.querySelector('.g-in'), over = () => inside.scrollHeight > inside.clientHeight + 3;
    if (!inside || node.dataset.fits) return;
    node.dataset.fits = 'yes';
    if (inside.scrollHeight < 1.5 * inside.clientHeight) for (let size = .96; over() && size > .75; size -= .04) inside.style.fontSize = `${size}em`;
    if (over()) { inside.style.removeProperty('font-size'); if (inside.clientHeight > 3 * LETTER) node.classList.add('g-more'); }
  }

  function made(n) {
    const c = colour(n.color), inside = [], is = n.kind;
    if (['note', 'graph'].includes(is) || n.title && is === 'app') inside.push(el('div.g-head', {}, named(n.title)));
    if (n.blocks) inside.push(el('div.g-in.m', {}, drawn(n.blocks), n.covered && el('p.m-p.g-dim', {}, 'Tap to see the answer')));
    if (is === 'heading') inside.push(named(n.text || 'Heading', 'div.g-h'));
    if (is === 'frame') inside.push(named(n.text, 'div.g-title'));
    if (is === 'web') inside.push(el('div.g-in.g-web', {}, n.title || n.text.replace(/^\w+:(\/\/)?(www\.)?/, '')));
    if (is === 'picture') inside.push(el('div.g-picture', { 'data-picture': n.path }, !n.path && n.title));
    if (is === 'graph') inside.push(n.boxes ? small(n) : el('p.g-dim', {}, n.gone ? 'This graph isn’t there.' : 'There’s nothing on it yet.'));
    if (is === 'file') inside.push(el('div.g-in', {}, n.text));
    if (is === 'note' && n.gone) inside.push(el('p.g-in.g-dim', {}, 'This note isn’t there.'));
    if (is === 'pad') inside.push(svg('svg', { class: 'g-ink', 'aria-hidden': 'true' }));
    const label = n.title || (n.blocks ? n.blocks.map(b => words(b.in)).join(' ').trim() || 'Empty' : n.text) || 'Empty', name = ['frame', 'heading', 'pad', 'picture'].includes(is) ? null : named(label.slice(0, 200), 'span');
    // (what's in it is as large as usual, in a box that's made as large as the node's scale)
    const node = el(`div.g-box.g-${is}${n.gone ? '.g-gone' : ''}`, { 'data-id': n.id, role: 'button', tabindex: 0, 'aria-label': `${{ note: 'Note', graph: 'Graph', frame: 'Frame', picture: 'Picture', pad: 'Handwriting' }[is] ?? 'Box'}: ${label.slice(0, 80)}`, style: { left: `${n.x}px`, top: `${n.y}px`, width: `${n.w}px`, height: `${n.h}px`, '--s': n.scale, ...c && { '--c': c } } },
      el('div.g-full', { 'data-paper': is === 'pad' ? n.text : null }, inside), name && el('div.g-far', {}, name));
    watching.observe(node);
    return { ...n, node, name, label: label.length > 50 ? `${label.slice(0, 50).replace(/\s\S*$/, '')} …` : label };
  }
  /** Another graph, small. */
  function small(n) {
    const [a, b, c, d] = n.round;
    return svg('svg', { class: 'g-small', 'aria-hidden': 'true', viewBox: `${a} ${b} ${c - a} ${d - b}` }, ...n.between.map(x => svg('path', { d: curve(x) })), ...n.boxes.map(([x, y, w, h, color, kind]) => { const its = svg('rect', { x, y, width: w, height: h, class: kind === 'frame' ? 'g-frame' : null }); if (colour(color)) its.style.setProperty('--c', colour(color)); return its; }));
  }

  /** An arrow's head at the end of a curve that comes from (x, y). */
  function head([tx, ty], [x, y], size) {
    const far = Math.hypot(tx - x, ty - y) || 1, [dx, dy] = [(tx - x) / far, (ty - y) / far], out = size * .5, [bx, by] = [tx - dx * size * 1.2, ty - dy * size * 1.2];
    return `M${tx} ${ty}L${bx - dy * out} ${by + dx * out}L${bx + dy * out} ${by - dx * out}Z`;
  }
  function madeLine(e) {
    const c = e.curve, s = e.scale, g = svg('g', { 'data-id': e.id, class: e.dash || null, role: 'button', 'aria-label': `Line${e.label ? `: ${e.label}` : ''}` });
    const heads = (e.arrows[1] ? head(c.slice(6), c.slice(4, 6), 9 * s) : '') + (e.arrows[0] ? head(c.slice(0, 2), c.slice(2, 4), 9 * s) : '');
    g.append(svg('path', { d: curve(c), class: 'g-hit' }), svg('path', { d: curve(c) }), ...heads ? [svg('path', { d: heads, class: 'g-arrow' })] : []);
    g.style.setProperty('--s', s);
    if (colour(e.color)) g.style.setProperty('--c', colour(e.color));
    let label = null;
    if (e.label) { label = named(e.label, 'div.g-label'); for (const [k, v] of Object.entries({ left: `${e.at[0]}px`, top: `${e.at[1]}px`, '--s': s })) label.style.setProperty(k, v); label.dataset.id = e.id; }
    return { ...e, node: g, label };
  }
  function drawLine(e) {
    const had = edges.get(e.id), its = madeLine(e);
    if (had) { had.node.replaceWith(its.node); had.label?.remove(); } else (e.words ? over : lines).append(its.node);
    if (its.label) { (e.words ? upper : labels).append(its.label); its.label.hidden = 12 * cam.k * e.scale < 5; }
    its.node.classList.toggle('on', chosen === e.id);
    edges.set(e.id, its);
  }
  function drawBox(n) {
    const had = nodes.get(n.id), its = made(n);
    if (had) had.node.replaceWith(its.node); else (n.kind === 'frame' ? frames : boxes).append(its.node);
    nodes.set(n.id, its);
    its.node.classList.toggle('on', chosen === n.id);
    far(its);
  }
  function drawInk(all) {
    const stroke = s => {
      const g = svg('g', { transform: `translate(${s.x} ${s.y})`, 'stroke-width': s.edge }, svg('path', { d: s.way }), ...(s.ends ?? []).map(([x, y, r]) => svg('circle', { cx: x, cy: y, r })));
      if (colour(s.color)) g.style.setProperty('--c', colour(s.color));
      return g;
    };
    ink.replaceChildren(...all.filter(s => !s.pad).map(stroke));
    for (const [id, n] of nodes) if (n.kind === 'pad') n.node.querySelector('.g-ink').replaceChildren(...all.filter(s => s.pad === id).map(stroke));
    if (its) its.ink = all;
  }

  /** Lines that are from a word begin there: Python says how they go when it's known where the words are. */
  async function fromWords(some) {
    const places = {}, r = view.getBoundingClientRect();
    for (const e of some) {
      if (!e.words) continue;
      for (const id of [e.a, e.b]) fit(nodes.get(id).node);
      places[e.id] = [[e.a, e.words[0]], [e.b, e.words[1]]].map(([id, w]) => w.length ? wordBox(nodes.get(id), w, r) : null);
    }
    if (!Object.keys(places).length) return;
    for (const e of await ask('graph_words', { places })) drawLine(e);
    for (const old of over.querySelectorAll('.g-under')) if (!edges.has(old.dataset.of) || places[old.dataset.of]) old.remove();
    for (const [id, both] of Object.entries(places)) for (const b of both) if (b) { const u = svg('path', { d: `M${b[0]} ${b[3]}H${b[2]}`, class: 'g-under', 'data-of': id }), c = colour(edges.get(id).color); if (c) u.style.setProperty('--c', c); over.append(u); }
  }
  /** Where a word in a box is on the plane: w is the word, and how many of the same are before it. */
  function wordBox(n, [text, before], r) {
    const walk = document.createTreeWalker(n.node.querySelector('.g-in') ?? n.node, NodeFilter.SHOW_TEXT);
    let last = null;
    for (let t; (t = walk.nextNode());) for (const m of t.data.matchAll(WORD)) if (m[0] === text) { last = [t, m.index]; if (!before--) { walk.currentNode = walk.root; return rect(last); } }
    return last && rect(last);
    function rect([t, at]) {
      const its = new Range();
      its.setStart(t, at);
      its.setEnd(t, at + text.length);
      const q = its.getBoundingClientRect(), [x, y] = [cam.x + (q.left - r.left) / cam.k, cam.y + (q.top - r.top) / cam.k], out = [x, y, x + q.width / cam.k, y + q.height / cam.k];
      return q.width && out[3] <= n.y + n.h ? out : null;
    }
  }

  // -------------------------------------------------------------- fingers
  const fingers = new Map();
  let began = null, drag = null, speed = [0, 0], tapped = { t: 0 }, asking = false;
  function down(e) {
    if (!cam || e.button > 0) return;
    cancelAnimationFrame(going);
    fingers.set(e.pointerId, [e.clientX, e.clientY]);
    view.setPointerCapture(e.pointerId);
    speed = [0, 0];
    if (fingers.size === 1) {
      const id = e.target.closest('[data-id]')?.dataset.id;
      began = { x: e.clientX, y: e.clientY, id, t: e.timeStamp, still: true };
      if (id && id === chosen && nodes.has(id) && !joins) drag = { id, by: [0, 0] };
    } else { began = null; letGo(false); }
    view.classList.add('moving');
  }
  function move(e) {
    const was = fingers.get(e.pointerId);
    if (!was || !cam) return;
    const now = [e.clientX, e.clientY];
    if (began?.still && Math.hypot(now[0] - began.x, now[1] - began.y) < STILL) return;
    if (began) began.still = false;
    if (fingers.size === 2) {                          // (two fingers: what's under them stays under them)
      const [other] = [...fingers].filter(([id]) => id !== e.pointerId).map(([, at]) => at), k = Math.hypot(now[0] - other[0], now[1] - other[1]) / Math.max(1, Math.hypot(was[0] - other[0], was[1] - other[1]));
      const [px, py] = plane((was[0] + other[0]) / 2, (was[1] + other[1]) / 2);
      zoom((now[0] + other[0]) / 2, (now[1] + other[1]) / 2, k, px, py);
    } else if (drag) {
      drag.by = [drag.by[0] + (now[0] - was[0]) / cam.k, drag.by[1] + (now[1] - was[1]) / cam.k];
      dragged();
    } else if (fingers.size === 1) {
      cam = { ...cam, x: cam.x - (now[0] - was[0]) / cam.k, y: cam.y - (now[1] - was[1]) / cam.k };
      speed = [.7 * speed[0] + .3 * (now[0] - was[0]), .7 * speed[1] + .3 * (now[1] - was[1])];
      speed.t = e.timeStamp;
      look();
    }
    fingers.set(e.pointerId, now);
  }
  /** Make it so many times as large, with this place of the plane at that one of the screen. */
  function zoom(x, y, by, px, py) {
    const k = Math.max(.02, Math.min(NEAREST, cam.k * by)), r = view.getBoundingClientRect();
    cam = { k, x: px - (x - r.left) / k, y: py - (y - r.top) / k };
    look();
  }
  function wheel(e) {
    e.preventDefault();
    if (!cam) return;
    if (e.ctrlKey || Math.abs(e.deltaY) >= 50 && !e.deltaX) zoom(e.clientX, e.clientY, Math.exp(-e.deltaY / (e.ctrlKey ? 100 : 500)), ...plane(e.clientX, e.clientY));
    else { cam = { ...cam, x: cam.x + e.deltaX / cam.k, y: cam.y + e.deltaY / cam.k }; look(); }
    remember();
  }
  function up(e) {
    if (!fingers.delete(e.pointerId) || fingers.size) return;
    view.classList.remove('moving');
    const its = began, fine = e.type === 'pointerup';
    began = null;
    if (its?.still) { drag = null; if (fine) tap(its); return; }
    if (drag) { letGo(fine); return; }
    if (its && fine && e.timeStamp - (speed.t ?? 0) < 60 && Math.hypot(...speed) > 2 && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      const on = () => { speed = speed.map(v => v * .95); cam = { ...cam, x: cam.x - speed[0] / cam.k, y: cam.y - speed[1] / cam.k }; look(); if (Math.hypot(...speed) > .4) going = requestAnimationFrame(on); else remember(); };
      going = requestAnimationFrame(on);
    } else remember();
  }
  function key(e) {
    const id = e.target.closest('[data-id]')?.dataset.id, by = { ArrowLeft: [-60, 0], ArrowRight: [60, 0], ArrowUp: [0, -60], ArrowDown: [0, 60] }[e.key];
    if (!cam || !box.node.hidden && by) return;
    if ((e.key === 'Enter' || e.key === ' ') && id) { e.preventDefault(); tap({ id }); } else if (by) { e.preventDefault(); goTo({ k: cam.k, x: cam.x + by[0] / cam.k, y: cam.y + by[1] / cam.k }); } else if (e.key === '+' || e.key === '-') zoom(...(r => [r.left + r.width / 2, r.top + r.height / 2])(view.getBoundingClientRect()), e.key === '+' ? 1.25 : .8, ...middle());
  }

  /** What's being moved goes with the finger, and its lines follow as fast as they can. */
  function dragged() {
    const { by, id } = drag;
    for (const i of carried ?? [id]) { const n = nodes.get(i); if (n) n.node.style.transform = `translate(${by[0]}px, ${by[1]}px)`; }
    if (asking) return;
    asking = true;
    ask('graph_follow', { id, by }).then(all => { if (drag) for (const e of all) drawLine(e); }, () => {}).finally(() => { asking = false; });
  }
  async function letGo(fine) {
    const its = drag;
    drag = null;
    if (!its) return;
    tapped = { t: 0 };
    if (fine && Math.hypot(...its.by) > 1) { await change('graph_move', { id: its.id, by: its.by }); return; }
    for (const i of carried ?? [its.id]) nodes.get(i)?.node.style.removeProperty('transform');
    for (const e of await ask('graph_follow', { id: its.id, by: [0, 0] })) drawLine(e);
  }

  // -------------------------------------------------------------- a tap
  function tap({ id, x, y }) {
    const twice = performance.now() - tapped.t < TWICE && id && tapped.id === id;
    tapped = { t: performance.now(), id };
    if (joins) { if (id && nodes.has(id) && id !== joins) join(id); else if (!id || id === joins) said('Tap the box that the line is to go to.', true); return; }
    if (twice && nodes.has(id)) { goTo(around(placeOf(nodes.get(id)), 1.2)); return; }
    if (!id) { box.close(); return; }
    if (nodes.has(id)) openBox(nodes.get(id)); else if (edges.has(id)) openLine(edges.get(id));
  }
  function choose(id) {
    for (const x of [nodes.get(chosen), edges.get(chosen)]) x?.node.classList.remove('on');
    [chosen, carried] = [id, null];
    for (const x of [nodes.get(id), edges.get(id)]) x?.node.classList.add('on');
    if (nodes.get(id)?.kind === 'frame') ask('graph_carried', { id }).then(all => { if (chosen === id) carried = all; }, () => {});
  }

  /** A box was tapped: all that's in it, and what can be done with it. */
  function openBox(n) {
    const inside = el('div.m', { onclick: e => { const w = wordAt(e); if (w) aWord(box, w); } }), is = n.kind;
    const follow = to => go(to, is === 'note' ? n.path : path, box), all = blocks => { fill(inside, drawn(blocks, { link: follow })); pictured(inside, read); };
    const title = is === 'frame' ? n.text || 'A frame' : is === 'heading' ? n.text || 'A heading' : is === 'pad' ? 'Handwriting' : n.title || (is === 'web' ? 'An address' : is === 'text' ? 'A text' : 'A box');
    const button = (says, does, its = '') => el(`button${its}`, { onclick: does }, says), opens = { note: 'note', graph: 'graph' }[is];
    box.open(named(title, 'h2'), el('div.row', {},
      opens && !n.gone && button('Open it', () => app.go({ at: opens, path: n.path }), '.primary'), is === 'web' && /^https?:/i.test(n.text) && el('a.button.primary', { href: n.text, target: '_blank', rel: 'noopener noreferrer' }, 'Open it'),
      ['text', 'heading', 'frame', 'web'].includes(is) && button('Change', () => write(n)), button('Draw a line', () => begin(n)), button('Take it off', () => change('graph_delete', { id: n.id }).then(() => { box.close(); if (is === 'note') said('It’s off the graph. The note is still in its folder.'); }))),
    is === 'web' && el('p.small', {}, n.text), inside, el('p.small', {}, is === 'app' && 'This is worked out on your computer. Here it’s as it was there last. ', 'Drag it to put it somewhere else, or ', el('span.g-moves', {}, 'move it: ', [['←', 'left', -1, 0], ['↑', 'up', 0, -1], ['↓', 'down', 0, 1], ['→', 'right', 1, 0]].map(([says, way, x, y]) =>
      el('button.plain', { 'aria-label': `Move it ${way}`, onclick: () => change('graph_move', { id: n.id, by: [80 * x * n.scale, 80 * y * n.scale] }).then(() => show(nodes.get(n.id))) }, says)))), ofLines(n));
    choose(n.id);
    show(n);
    if (n.covered) fill(inside, drawn(n.blocks, { link: follow }), el('button', { onclick: async () => all(await ask('note_shown', { text: n.text, at: path })) }, 'See the answer'));
    else if (is === 'note' && n.more) ask('note', { path: n.path }).then(its => all(its.blocks), e => fill(inside, app.trouble(e)));
    else if (n.blocks) all(n.blocks);
    if (is === 'picture' && n.path) { inside.append(el('div.g-whole', { 'data-picture': n.path })); pictured(inside, read); }
  }
  /** The lines from a box and to it, by what's at their other ends. */
  function ofLines(n) {
    const its = [...edges.values()].filter(e => e.a === n.id || e.b === n.id);
    return its.length > 0 && el('details.more', {}, el('summary', {}, `Its lines: ${its.length}`), menu(its.map(e => [[e.a === n.id ? `To ${nodes.get(e.b).label}` : `From ${nodes.get(e.a).label}`, e.label && el('span.small', {}, ` ${e.label}`)], () => openLine(e), 'line'])));
  }
  /** All there is on it, from the top left to the bottom right, for somebody who can't see where it is, or can't find it. */
  function every() {
    const kinds = { note: ['Note', 'page'], graph: ['Graph', 'notes'], frame: ['Frame', 'fit'], heading: ['Heading', 'text'], picture: ['Picture', 'copy'], pad: ['Handwriting', 'pen'] };
    const all = [...nodes.values()].sort((a, b) => Math.round(a.y / 100) - Math.round(b.y / 100) || a.x - b.x);
    box.open('Everything on it', all.length ? menu(all.map(n => { const [kind, pic] = kinds[n.kind] ?? ['Box', 'text']; return [[el('span.small', {}, `${kind} `), named(n.label)], () => { box.close(); openBox(nodes.get(n.id)); }, pic]; })) : el('p.small', {}, 'There’s nothing on it yet.'));
  }
  function openLine(e) {
    const ends = [nodes.get(e.a), nodes.get(e.b)];
    box.open(e.label ? named(e.label, 'h2') : 'A line', el('p.small', {}, `From ${ends[0].label} to ${ends[1].label}`), line({ label: 'What it says', value: e.label, button: 'Write it', may: () => true, does: text => change('graph_write', { id: e.id, text }).then(() => box.close()) }),
      el('div.row', {}, el('button', { onclick: () => change('graph_delete', { id: e.id }).then(() => box.close()) }, 'Take it off'), ends.map((n, k) => el('button', { onclick: () => openBox(nodes.get(n.id)) }, k ? 'Where it goes' : 'Where it’s from'))));
    choose(e.id);
  }

  // -------------------------------------------------------------- changing it
  let telling = 0;
  /** Say something over the graph, for a while. stay: till something else is said. */
  function said(text, stay = false) {
    clearTimeout(telling);
    fill(told, text && [el('span', {}, text), stay && el('button', { onclick: () => { joins = null; said(''); } }, 'Leave it')]);
    if (text && !stay) telling = setTimeout(() => fill(told), 4000);
  }

  /** Have Python change it, and draw what's different. words: the words that lines are from may be somewhere else now. */
  async function change(what, about, words = false) {
    try {
      const got = await ask(what, about);
      for (const id of got.gone) {
        nodes.get(id)?.node.remove();
        edges.get(id)?.node.remove();
        edges.get(id)?.label?.remove();
        for (const x of [nodes, edges]) x.delete(id);
        for (const u of over.querySelectorAll('.g-under')) if (u.dataset.of === id) u.remove();
      }
      for (const n of got.nodes) drawBox(n);
      for (const e of got.lines) drawLine(e);
      if (got.ink || got.nodes.some(n => n.kind === 'pad')) drawInk(got.ink ?? its.ink);
      back.disabled = !got.undo;
      if (words || got.lines.some(e => e.words)) await fromWords(got.lines);
      empty();
      app.wrote();
      return got;
    } catch (e) { said(`That didn’t work: ${e.message}`); throw e; }
  }
  const empty = () => { if (its && !nodes.size && !its.ink.length) said('There’s nothing on it yet. Tap + to put something here.', false); };

  /** How high a text is in a box so wide, and as it's shown there. */
  function high(blocks, wide) {
    const node = el('div.g-box.g-text.g-try', { style: { width: `${wide}px` } }, el('div.g-full', {}, el('div.g-in.m', {}, drawn(blocks))));
    boxes.append(node);
    const out = node.offsetHeight;
    node.remove();
    return Math.max(44, Math.ceil(out) + 2);
  }
  const wide = text => { const node = named(text, 'div.g-h'), at = el('div.g-box.g-heading.g-try', {}, node); boxes.append(at); const out = at.offsetWidth; at.remove(); return Math.ceil(out) + 12; };

  /** Write a text, new or changed. */
  function text(value, does) {
    const area = el('textarea', { rows: 4, 'aria-label': 'The text', autocomplete: 'off', spellcheck: 'false' }), button = el('button.primary', { onclick: e => area.value.trim() && doing(e.currentTarget, () => does(area.value.trim())) }, value ? 'Change it' : 'Put it there');
    area.value = value;
    box.open(value ? 'Change the text' : 'A text', el('div.field', {}, area, greekRow(area)), el('div.row', {}, button));
    area.focus();
  }
  function write(n) {
    const id = n.id;
    if (n.kind === 'text') {
      text(n.text, async now => {
        const w = n.w / n.scale, fitted = Math.abs(high(n.blocks, w) - n.h / n.scale) < 30, h = high(await ask('note_shown', { text: now, at: path }), w);
        await change('graph_write', { id, text: now, high: (fitted || h > n.h / n.scale ? h : n.h / n.scale) * n.scale }, true);
        box.close();
      });
      return;
    }
    const [says, label] = { heading: ['The heading', 'What it says'], frame: ['The frame', 'What it’s called'], web: ['The address', 'Where it leads'] }[n.kind];
    const form = line({ label, value: n.text, button: 'Change it', does: now => change('graph_write', { id, text: now }).then(() => box.close()) });
    box.open(says, form);
    form.querySelector('input').focus();
  }

  /** Something new goes in the middle of what's seen, and is chosen, so that it can be moved. */
  async function add(kind, its) {
    const got = await change('graph_add', { kind, near, ...its }), n = nodes.get(got.new);
    box.close();
    choose(n.id);
    show(n);
    said('Drag it to where it should be.');
  }
  function more() {
    if (!cam) return;
    box.close();
    near = middle();
    const asks = (says, label, button, does) => { const form = line({ label, button, does }); box.open(says, form); form.querySelector('input').focus(); };
    box.open('Put something on it', menu([
      ['A text', () => text('', async now => add('text', { text: now, size: await (async w => [w, high(await ask('note_shown', { text: now, at: path }), w)])(now.length > 240 ? 400 : 260) })), 'pen'],
      ['A heading', () => asks('A heading', 'What it says', 'Put it there', now => add('heading', { text: now, size: [wide(now), 60] })), 'text'],
      ['A note you have', pick, 'page'],
      ['A new note', () => asks('A new note', 'What it’s called', 'Put it there', async now => add('note', { text: await ask('note_make', { folder: path.split('/').slice(0, -1).join('/'), name: now }) })), 'plus'],
    ]));
  }
  /** Which note? */
  function pick() {
    const list = el('div'), look = async () => {
      const all = await ask('note_links', { typed: field.value.trim(), at: path });
      fill(list, all.length ? menu(all.map(x => [[named(x.name), x.where && el('span.small', {}, ` ${x.where}`)], e => doing(e.currentTarget, () => add('note', { text: x.path })), 'page'])) : el('p.small', {}, 'There’s no such note.'));
    };
    const field = el('input', { type: 'search', 'aria-label': 'Which note', placeholder: 'Which note?', autocomplete: 'off', autocapitalize: 'none', spellcheck: 'false', oninput: () => look().catch(() => {}) });
    box.open('A note you have', field, list);
    look().catch(e => fill(list, app.trouble(e)));
  }

  /** A line from this box: to which one? */
  function begin(n) { box.close(); joins = n.id; nodes.get(n.id).node.classList.add('on'); said('Tap the box that the line is to go to.', true); }
  async function join(id) {
    const from = joins;
    joins = null;
    said('');
    nodes.get(from)?.node.classList.remove('on');
    const got = await change('graph_connect', { a: from, b: id });
    if (edges.has(got.new)) openLine(edges.get(got.new));
  }

  // -------------------------------------------------------------- all of it
  let drawing = false;
  /** Draw it, or draw it again as something came from another device. */
  async function again() {
    if (!app.ready || drawing) return;
    drawing = true;
    try {
      if (!its) said('One moment…', false);
      its = await ask('graph', { path });
      if (its.trouble) { fill(told, el('span', {}, its.trouble)); return; }
      watching.disconnect();
      for (const x of [frames, labels, boxes, upper]) fill(x);
      lines.replaceChildren();
      over.replaceChildren();
      [nodes, edges] = [new Map(), new Map()];
      const first = !cam, had = kept.get('graph-views', []).find(v => v[0] === path);
      cam ??= { x: 0, y: 0, k: 1 };
      for (const n of its.nodes) drawBox(n);
      for (const e of its.lines) drawLine(e);
      drawInk(its.ink);
      const at = first && state.see && [...nodes.values()].find(n => n.path === state.see);
      if (first) { cam = at ? around(placeOf(at), 1) : had && !state.see ? { x: had[1], y: had[2], k: had[3] } : whole(); delete world.dataset.k; }
      look();
      if (at) { at.node.classList.add('on'); state.see = ''; }
      if (chosen && !nodes.has(chosen) && !edges.has(chosen)) box.close();
      back.disabled = !its.undo;
      said('');
      empty();
      await fromWords(its.lines);
    } catch (e) { said(''); fill(told, app.trouble(e)); } finally { drawing = false; }
  }
  const options = () => box.open(name, menu([['Everything on it, in a list', every, 'notes'], ...changes(path, box, { then: now => now ? app.swap({ at: 'graph', path: now }) : app.leave() })]));
  setTimeout(again);                                   // (once it's on the page, and known how large that is)
  return { title: name, whole: true, again, page: [el('div.graph', {}, el('div.r-top', {}, app.back(), named(name, 'h1.r-where'), back, el('button.icon', { 'aria-label': 'See all of it', onclick: () => cam && goTo(whole()) }, icon('fit')),
    el('button.icon', { 'aria-label': 'More', onclick: options }, icon('dots'))), view, told, el('button.g-plus.primary', { 'aria-label': 'Put something on it', onclick: more }, icon('plus')), box.node)] };
}
