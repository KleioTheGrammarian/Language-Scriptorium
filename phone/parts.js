// Small things that all the pages are made of.

/** Where to say what's wrong, and where people talk (as in maintenance/build_site.py). */
export const TELL = 'https://github.com/KleioTheGrammarian/language-scriptorium/issues', DISCORD = 'https://discord.gg/PMN7QvyKeN', KOFI = 'https://ko-fi.com/languagescriptorium';

/** An element: el('button.primary', { onclick }, 'Download'). What's given last goes in it; nothing, false and lists are fine. */
export function el(what, its = {}, ...inside) {
  const [name, ...classes] = what.split('.'), node = document.createElement(name || 'div');
  if (classes.length) node.className = classes.join(' ');
  for (const [k, v] of Object.entries(its)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else if (k === 'style') for (const [n, x] of Object.entries(v)) node.style.setProperty(n, x);
    else node.setAttribute(k, v === true ? '' : v);
  }
  return fill(node, inside);
}

/** Put this in an element, in place of what was there. */
export function fill(node, ...inside) {
  node.replaceChildren(...inside.flat(Infinity).filter(x => x !== undefined && x !== null && x !== false && x !== ''));
  return node;
}

const LINES = {
  today: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4', read: 'M12 6c-2-2-5-2-8-1.5V19c3-.5 6-.5 8 1.5 2-2 5-2 8-1.5V4.5C17 4 14 4 12 6zM12 6v14',
  train: 'M4 9v6M7 6.5v11M17 6.5v11M20 9v6M7 12h10', notes: 'M7 9l4 6M16.5 9l-3 6M7 7h7', more: 'M5 7h14M5 12h14M5 17h14',
  text: 'M3 18L8 6l5 12M4.8 14h6.4M15 18l3-7 3 7M16 15.5h4', forms: 'M4 5h16v14H4zM4 10h16M4 14.5h16M10 5v14', letters: 'M5 6l7 13 7-13zM9 14h6', both: 'M8.5 12m-5.5 0a5.5 5.5 0 1 0 11 0a5.5 5.5 0 1 0-11 0M15.5 12m-5.5 0a5.5 5.5 0 1 0 11 0a5.5 5.5 0 1 0-11 0', scan: 'M3 9h7M13 7a3.5 3.5 0 0 0 7 0M4 16h16', bell: 'M6 17V11a6 6 0 0 1 12 0v6l1.5 1.5h-15zM10 21h4', together: 'M4 9a8 8 0 0 1 14-2l2 2M20 4v5h-5M20 15a8 8 0 0 1-14 2l-2-2M4 20v-5h5',
  find: 'M4 11a6.5 6.5 0 1 0 13 0a6.5 6.5 0 1 0-13 0M16 16l4.5 4.5', back: 'M15 5l-7 7 7 7', on: 'M9 5l7 7-7 7',
  close: 'M6 6l12 12M18 6L6 18', pen: 'M5 19l1-4L16 5l3 3L9 18zM14 7l3 3', cards: 'M4 8h12v11H4zM8 8V5h12v11h-4', copy: 'M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19h14',
  dots: 'M12 5.5v.1M12 12v.1M12 18.5v.1', folder: 'M3 6h6l2 2.5h10V19H3z', page: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6', undo: 'M8 5L4 9l4 4M4 9h10a5.5 5.5 0 0 1 0 11H9', plus: 'M12 5v14M5 12h14',
  fit: 'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5', line: 'M5 19C10 19 14 5 18.5 5M14.5 4.5l4.5.5-1 4.5', trash: 'M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13',
  book: 'M6 4h12v16H6zM9 4v16', brush: 'M12 4a8 8 0 1 0 0 16zM12 4a8 8 0 0 1 0 16', about: 'M12 11v6M12 7.5v.1M4 12a8 8 0 1 0 16 0a8 8 0 1 0-16 0',
};
const DOTS = { notes: [[6, 7], [17, 7], [12, 17]] };

/** One of the app's line drawings. It says nothing to a screen reader: the words beside it do. */
export function icon(name) {
  const NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg'), line = document.createElementNS(NS, 'path');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  line.setAttribute('d', LINES[name]);
  svg.append(line);
  for (const [x, y] of DOTS[name] ?? []) {
    const dot = document.createElementNS(NS, 'circle');
    for (const [k, v] of Object.entries({ cx: x, cy: y, r: 2.2, fill: 'currentColor' })) dot.setAttribute(k, v);
    svg.append(dot);
  }
  return svg;
}

// ---------------------------------------------------------------- for somebody who hears the screen
/** Say something that a screen reader reads out, and that can't be seen. */
export function announce(text) {
  const at = document.getElementById('heard');
  if (!at) return;
  at.textContent = '';
  setTimeout(() => { at.textContent = text; }, 60);    // (it's only read out if it's something else than before)
}

/** Move the focus to something that isn't pressed, such as a heading: a screen reader goes on from there. */
export function goOnFrom(node) {
  if (!node || node === document.body) return;
  if (!node.matches('a, button, input, select, textarea, [tabindex]')) node.tabIndex = -1;
  node.focus({ preventScroll: true });
}

let last = null;                                       // what was pressed last
/** What's in focus, or was pressed last: not every phone puts the focus on what's tapped. */
export const whereNow = () => document.activeElement && document.activeElement !== document.body ? document.activeElement : last?.isConnected ? last : null;

const PRESSED = 'button, a[href], select, summary, input[type=checkbox], input[type=radio]';
const nameOf = x => `${x.tagName} ${x.getAttribute('aria-label') ?? x.textContent.trim()}`;
/** What was pressed is often drawn anew, or can't be pressed for a moment, and then the focus is nowhere: a screen reader would begin
 * again at the top. It's put on the same thing again, or if that's gone, on the heading of where it was. */
export function keepTheFocus() {
  let looking = 0;
  document.addEventListener('click', e => {
    const b = e.target.closest?.(PRESSED);
    if (!b) return;
    last = b;
    const name = nameOf(b), its = b.closest('.sheet, main') ?? document.body, began = Date.now();
    clearInterval(looking);
    looking = setInterval(() => {
      const lost = !document.activeElement || document.activeElement === document.body;
      if (!lost && document.activeElement !== b || Date.now() - began > 4000) { clearInterval(looking); return; }
      if (!lost || b.disabled) return;
      if (b.isConnected && b.checkVisibility?.() !== false) { b.focus({ preventScroll: true }); return; }
      const now = its.isConnected && !its.hidden ? its : document.querySelector('main');
      goOnFrom([...now.querySelectorAll(PRESSED)].find(x => !x.disabled && nameOf(x) === name) ?? now.querySelector('h1, h2'));
      clearInterval(looking);
    }, 120);
  }, true);
}

const GREEK = /[Ͱ-Ͽἀ-῿]/;
/** What language a word is in, for its font and for a screen reader. */
export const langOf = word => GREEK.test(word) ? 'grc' : 'la';
/** A name that may be in Greek. */
export const named = (text, what = 'span') => el(what, { lang: GREEK.test(text) ? 'grc' : null }, text);
/** A Greek or Latin word. */
export const word = (text, what = 'span.word') => el(what, { lang: langOf(text) }, text);

export const size = bytes => bytes < 1e5 ? `${Math.ceil(bytes / 1000)} KB` : bytes < 9.5e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.round(bytes / 1e6)} MB`;

/** What's kept from one visit to the next, of no great importance. */
export const kept = {
  get(name, otherwise) { try { return JSON.parse(localStorage.getItem(name)) ?? otherwise; } catch { return otherwise; } },
  set(name, its) { try { localStorage.setItem(name, JSON.stringify(its)); } catch { /* (it's not of great importance) */ } },
};
