// Your notes: the list of them, one to read, one to write in, and the trash. A graph of them is graph.js's.
import { app } from './app.js';
import { doing } from './cards.js';
import { greekRow } from './greek.js';
import { drawn, pictured, wordAt, words } from './markdown.js';
import { sure } from './packs.js';
import { announce, el, fill, icon, langOf, named, word } from './parts.js';
import { ask, send } from './python.js';
import { line, menu, sheet } from './sheet.js';
import { everyWord, into } from './words.js';

const PAUSE = 250, SAVES = 1200;                       // milliseconds without a letter typed: before it's looked for, and before it's saved
const n = (x, one) => `${x.toLocaleString('en')} ${one}${x === 1 ? '' : 's'}`;
export const read = path => send('file', { path });
/** Open a note or a graph, or go into a folder. */
export const openIt = its => app.go(its.folder === true ? { at: 'notes', folder: its.path } : { at: its.graph ? 'graph' : 'note', path: its.path, line: its.number });

// ---------------------------------------------------------------- the list
export function notes(state) {
  const folder = state.folder ?? '', list = el('div'), up = sheet();
  let turn = 0, late = 0, came = false;
  const field = el('input', { type: 'search', 'aria-label': 'Search your notes', placeholder: 'Search your notes', autocomplete: 'off', autocapitalize: 'none', autocorrect: 'off', spellcheck: 'false', enterkeyhint: 'search',
    oninput: () => { clearTimeout(late); late = setTimeout(again, PAUSE); }, onkeydown: e => { if (e.key === 'Enter') { again(); field.blur(); } },
    onfocus: () => document.body.classList.add('typing'), onblur: () => document.body.classList.remove('typing') });
  field.value = state.text ?? '';

  async function again() {
    const mine = ++turn, text = field.value.trim();
    clearTimeout(late);
    if (field.value !== (state.text ?? '')) { state.text = field.value; app.remember({ text: field.value }); }
    if (!app.ready) { fill(list, el('p.small', {}, 'One moment…')); return; }
    try {
      const its = text ? await ask('find_notes', { text }) : await ask('notes_in', { folder });
      const tags = !text && !folder && its.inside.length ? await ask('note_tags') : [];
      if (mine !== turn) return;
      fill(list, text ? found(its, text) : inside(its, tags));
      if (text) announce(its.length ? n(its.length, 'note') : list.textContent);
      if (!came) app.settled();
      came = true;
    } catch (e) { if (mine === turn) fill(list, app.trouble(e)); }
  }

  const found = (its, text) => its.length ? el('ul.list', { 'aria-label': 'What was found' }, its.map(x => row(x, marked(x))))
    : el('p.lead', {}, `No note has “${text}” in it.`);

  function inside(its, tags) {
    const empty = !its.inside.length;
    return [
      empty && !folder ? [el('p.lead', {}, 'Write down what you want to keep: what a passage means, a rule, a word. A graph has notes side by side, with lines between them.'),
        !app.step.dropbox && !app.step.folder && el('p.small', {}, 'Your notes from the computer come here when ', el('button.plain', { onclick: () => app.go({ at: 'together', tab: 'more' }) }, 'the two are in step'), '.')]
        : empty && el('p.lead', {}, 'There’s nothing in this folder yet.'),
      el('div.row.actions', {}, el('button.primary', { onclick: () => make('note') }, 'New note'), el('button', { onclick: () => make('graph') }, 'New graph')),
      its.lately.length > 0 && el('section', {}, el('h2', {}, 'Lately'), el('ul.list', {}, its.lately.map(x => row(x, [x.where && `${x.where} · `, x.said])))),
      !empty && el('section', {}, its.lately.length > 0 && el('h2', {}, 'All of them'), el('ul.list', {}, its.inside.map(x => row(x, x.folder ? n(x.n, 'note') : x.begins)))),
      tags.length > 0 && el('section', {}, el('h2', {}, 'Tags'), el('div.picks', {}, tags.map(([tag, k]) => el('button', { onclick: () => { field.value = `#${tag}`; again(); scrollTo({ top: 0 }); } }, `#${tag} ${k}`)))),
      its.trash > 0 && el('button.plain', { onclick: () => app.go({ at: 'notetrash' }) }, `In the trash: ${its.trash}`),
    ];
  }

  /** Something new: what it's to be called, and then it's opened. */
  function make(what) {
    const [says, button, does] = {
      note: ['A new note', 'Write it', async name => app.go({ at: 'writenote', path: await ask('note_make', { folder, name }), fresh: true })],
      graph: ['A new graph', 'Make it', async name => app.go({ at: 'graph', path: await ask('note_make', { folder, name, graph: true }) })],
      folder: ['A new folder', 'Make it', async name => { await ask('folder_make', { folder, name }); up.close(); again(); }],
    }[what];
    const form = line({ label: 'What it’s called', button, does: async name => { await does(name); app.wrote(); } });
    up.open(says, form);
    form.querySelector('input').focus();
  }

  const more = () => up.open(folder ? folder.split('/').at(-1) : 'Notes', menu([['New folder', () => make('folder'), 'folder'], ...folder ? changes(folder, up, { folder: true, then: path => path ? app.swap({ at: 'notes', folder: path }) : app.leave() }) : []]));
  again();
  return { title: 'Notes', again, page: [el('div.top', {}, folder && app.back(), el('div.n-title', {}, el('h1', { tabindex: -1 }, folder ? named(folder.split('/').at(-1)) : 'Notes'), folder.includes('/') && el('p.small', {}, folder.split('/').slice(0, -1).join(' › '))),
    el('button.icon', { 'aria-label': 'More', onclick: more }, icon('dots')), app.finder()), el('div.ask', {}, field), list, up.node] };
}

const row = (its, about) => el('li', {}, el('button.places', { onclick: () => openIt(its) }, icon(its.folder ? 'folder' : its.graph ? 'notes' : 'page'),
  el('span', {}, named(its.name, 'div.n-name'), about && about.length > 0 && el('div.small', {}, about))));

/** A line that something was found in, with that standing out. */
function marked(x) {
  const letters = [...x.line], out = [];
  let at = 0;
  for (const [a, b] of x.marks) { out.push(letters.slice(at, a).join(''), el('mark', {}, letters.slice(a, b).join(''))); at = b; }
  return [...out, letters.slice(at).join('')];
}

/** What can be done with a note, a graph or a folder as a whole: rows for a menu. then(path): where it is now, or "" if it's in the trash. */
export function changes(path, up, { folder = false, then }) {
  const name = path.split('/').at(-1).replace(folder ? /$^/ : /\.(md|canvas)$/i, ''), at = path.split('/').slice(0, -1).join('/');
  const went = async (what, its) => {
    const got = await ask(what, { path, ...its });
    up.close();
    app.wrote();
    if (got.failed) app.say(`${n(got.failed, 'note')} with a link to it couldn’t be changed.`);
    then(got.path);
  };
  return [
    ['Give it another name', () => { up.open('Another name', line({ label: 'What it’s called', value: name, button: 'Rename it', does: its => went('note_rename', { name: its }), may: its => its && its !== name })); up.node.querySelector('input').select(); }, 'pen'],
    ['Put it in another folder', async () => {
      const all = ['', ...await ask('note_folders')].filter(f => f !== at && !(folder && (f === path || f.startsWith(`${path}/`))));
      up.open('Which folder?', all.length ? menu(all.map(f => [f ? f.replaceAll('/', ' › ') : 'In none', e => doing(e.currentTarget, () => went('note_move', { folder: f })), 'folder'])) : el('p.small', {}, 'There’s no other folder yet.'));
    }, 'folder'],
    ['Delete it', async () => {
      const id = await ask('note_delete', { path });
      up.close();
      app.wrote();
      then('');
      app.say(`“${name}” is in the trash.`, el('button', { onclick: async () => { app.say(''); await ask('note_restore', { id }); app.wrote(); app.again(); } }, 'Undo'));
      setTimeout(() => app.say(''), 8000);
    }, 'trash'],
  ];
}

// ---------------------------------------------------------------- one to read
export function note(state) {
  const { path } = state, body = el('div.m', { onclick: tapped }, el('p.small', {}, 'One moment…')), more = el('div'), up = sheet();
  const name = path.split('/').at(-1).replace(/\.md$/i, ''), where = path.split('/').slice(0, -1).join(' › ');
  let shown = false;

  function show(its) {
    // (a heading that only says its name again needn't be there twice)
    const blocks = its.blocks[0]?.k === 'head' && words(its.blocks[0].in).trim() === its.name ? its.blocks.slice(1) : its.blocks;
    fill(body, its.empty ? el('p.lead', {}, 'There’s nothing in it yet.') : drawn(blocks, { link: follow, tick: k => ask('note_tick', { path, line: k }).then(got => { show(got); app.wrote(); }, e => app.say(e.message)) }));
    fill(more, el('div.row.actions', {}, its.sound && el('button.primary', { onclick: write }, 'Write in it'), el('button', { onclick: () => toGraph(path, up) }, 'Put it on a graph'), el('button.heard', { onclick: every }, 'Its Greek and Latin words, in a list')),
      its.back.length > 0 && el('section', {}, el('h2', {}, 'Where it’s linked from'), el('ul.list', {}, its.back.map(x => row(x, x.line)))));
    pictured(body, read);
    if (shown) return;
    shown = true;
    const at = state.line >= 0 && !state.y ? [...body.children].filter(x => +x.dataset.n <= state.line).at(-1) : null;
    if (at) { at.scrollIntoView({ block: 'center', behavior: 'instant' }); at.classList.add('gone-to'); setTimeout(() => at.classList.remove('gone-to'), 1500); } else app.settled();
  }
  const again = async () => {
    if (!app.ready) return;
    try { show(await ask('note', { path })); } catch (e) { fill(body, app.trouble(e)); fill(more); }
  };
  const write = () => app.go({ at: 'writenote', path });
  const follow = to => go(to, path, up);
  function tapped(e) { const its = wordAt(e); if (its) aWord(up, its); }
  /** Its Greek and Latin words in a list, for somebody who can't tap one, as they hear the text. */
  const every = () => {
    const all = everyWord(body);
    up.open('Its Greek and Latin words', all.length ? menu(all.map(w => [word(w), () => aWord(up, w), 'find'])) : el('p.small', {}, 'There are none in it.'));
  };

  const options = () => up.open(name, menu([['Put it on a graph', () => toGraph(path, up), 'notes'], ...changes(path, up, { then: now => now ? app.swap({ at: 'note', path: now }) : app.leave() })]));
  again();
  return { title: name, again, page: [el('div.top', {}, app.back(), el('div.n-title', {}, el('h1', { tabindex: -1 }, named(name)), where && el('p.small', {}, where)), el('button.icon', { 'aria-label': 'Write in it', onclick: write }, icon('pen')),
    el('button.icon', { 'aria-label': 'More', onclick: options }, icon('dots'))), body, more, up.node] };
}

/** Follow a link of a note, or of a graph: `at` is where it's from. */
export async function go(to, at, up) {
  try {
    if (to.k === 'tag') app.go({ at: 'notes', text: `#${to.t}`, tab: 'notes' });
    else if (to.k === 'note' && to.path) { if (to.path !== at) openIt(to); }
    else if (to.k === 'note') {
      up.open(named(to.t, 'h2'), el('p', {}, 'There’s no note of that name yet.'), el('div.row', {}, el('button.primary', { onclick: e => doing(e.currentTarget, async () => {
        const path = await ask('note_missing', { target: to.t, at });
        app.wrote();
        app.go({ at: 'writenote', path, fresh: true });
      }) }, 'Write it')));
    } else if (to.k === 'text') {
      if (!to.here) { app.go({ at: 'text', urn: to.t }); return; }
      const at = await ask('go', { urn: to.t, to: to.part.split('-')[0] });
      app.go({ at: 'reader', urn: to.t, page: at?.page ?? 0, tapped: at ? [at.p, at.s] : null });
    }
  } catch (e) { app.say(e.message); setTimeout(() => app.say(''), 4000); }
}

/** A Greek or Latin word of a note: what it is, and its card. */
export async function aWord(up, form) {
  const lang = langOf(form), box = el('div', {}, el('p.small', {}, 'One moment…'));
  up.open(el('span.word.r-form', { lang }, form), box);
  try {
    const its = await ask('word_in_note', { form }), [first, ...others] = its.heads, more = el('div.r-more'), status = el('div', { role: 'status' });
    const show = async head => {
      const card = await ask('offer', { word: head.head });
      fill(more);
      fill(status);
      fill(box, el('p.r-from', {}, head.head !== form && ['from ', word(head.head)]), head.gloss && el('p.r-gloss', {}, head.gloss),
        !app.here[lang].length && el('p.note', {}, `With a ${lang === 'grc' ? 'Greek' : 'Latin'} dictionary on your phone, you’d see what it means. `, el('button.plain', { onclick: () => app.go({ at: 'packs' }) }, 'Get one')), status,
        el('div.row', {}, card.have ? el('button', { onclick: () => app.go({ at: 'card', card: card.have }) }, 'Its card') : head.gloss && el('button.primary', { onclick: e => doing(e.currentTarget, async () => {
          const got = await ask('save', { front: card.front, back: card.back, deck: card.deck, unit: card.unit });
          await show(head);
          if (got.trouble) throw new Error(got.trouble);
          app.dayNow();
          fill(status, el('p.note', {}, got.id ? `On a card: ${card.front} / ${card.back}` : `You have a card like it already: ${got.already.front}`));
        }) }, 'Add a card'), el('button', { onclick: () => { up.node.classList.add('high'); into(more, head.head); } }, 'Dictionary')),
        its.heads.length > 1 && el('p.small', {}, 'It could also be from ', its.heads.filter(h => h !== head).map((h, i) => [i > 0 && ', ', el('button.plain.word', { lang, onclick: () => show(h) }, h.head)]), '.'), more);
    };
    await show(first);
  } catch (e) { fill(box, app.trouble(e)); }
}

/** Put a note on a graph: on which one? */
export async function toGraph(path, up) {
  const put = graph => e => doing(e.currentTarget, async () => {
    const its = await ask('note_on_graph', { path, graph });
    app.wrote();
    up.open(el('h2', {}, its.had ? 'It’s on there already' : `It’s on “${its.name}” now`), el('div.row', {}, el('button.primary', { onclick: () => app.go({ at: 'graph', path: its.path, see: path }) }, 'Go there'), el('button', { onclick: up.close }, 'Stay here')));
  });
  try {
    const all = await ask('note_links', { typed: '', graphs: true });
    up.open('On which graph?', menu([...all.map(g => [named(g.name), put(g.path), 'notes']), ['A new graph', put(''), 'plus']]));
  } catch (e) { app.say(e.message); }
}

// ---------------------------------------------------------------- writing
const TOOLS = [['heading', 'H', 'A heading'], ['bold', 'B', 'Bold'], ['italic', el('em', {}, 'I'), 'Italics'], ['marked', el('mark', {}, 'A'), 'Marked'], ['list', '•', 'A list'], ['numbers', '1.', 'A numbered list'], ['tasks', '☐', 'Things to do'], ['quote', '❝', 'A quotation']];
const LINK = /\[\[([^[\]\n|]*)$/;
// (JavaScript counts some signs as two letters, and Python none)
const long = text => [...text].length, upTo = (text, k) => [...text].slice(0, k).join('').length;

export function writenote(state) {
  const { path } = state, name = path.split('/').at(-1).replace(/\.md$/i, ''), told = el('span.small', { role: 'status' }), links = el('div.n-links', { hidden: true });
  const area = el('textarea.n-text', { 'aria-label': 'What’s in the note', autocomplete: 'off', spellcheck: 'false', placeholder: 'Write here…', disabled: true, oninput: typed, onclick: offer, onblur: () => save(), onkeyup: e => { if (e.key.startsWith('Arrow')) offer(); } });
  let had = null, late = 0, saving = null, looks = 0, broken = false;

  /** Save what's there, if it isn't saved yet: at once, or if it's just being saved, after that. */
  function save() {
    clearTimeout(late);
    if (saving) return saving.then(save);
    if (had === null || area.value === had) return Promise.resolve();
    saving = (async text => {                          // (Python hears of it before this comes back, so that the next page has it already)
      try {
        const { other } = await ask('note_save', { path, text });
        had = text;
        broken = false;
        told.textContent = area.value === text ? 'Saved' : '';
        app.wrote();
        if (other) app.say(`It was changed on another device too. What’s written there is kept as “${other}”.`, el('button', { onclick: () => app.say('') }, 'Close'));
      } catch (e) { broken = true; told.textContent = 'Not saved'; app.say(`It couldn’t be saved: ${e.message}`, el('button', { onclick: () => { app.say(''); save(); } }, 'Try again')); }
      saving = null;
    })(area.value);
    return saving;
  }

  function put(from, to, text, a = from + text.length, b = a) {
    area.focus();
    area.setSelectionRange(from, to);
    // (so that it can be undone like what's typed; where that can't be, it's only put in)
    if (!(text ? document.execCommand('insertText', false, text) : from === to || document.execCommand('delete')) || area.value.slice(from, from + text.length) !== text) area.setRangeText(text, from, area.selectionEnd, 'end');
    area.setSelectionRange(a, b);
    later();
  }
  const later = () => { if (!broken) told.textContent = ''; clearTimeout(late); late = setTimeout(save, SAVES); };

  /** Something has been typed. After a new line in a list there's the next item of it. */
  async function typed(e) {
    later();
    if (e.inputType === 'insertLineBreak' || e.inputType === 'insertParagraph') {
      const at = area.selectionStart, before = area.value.slice(0, at - 1), from = before.lastIndexOf('\n') + 1, line = before.slice(from), was = area.value;
      const next = /^[\s>]*([-*+>]|\d+[.)])/.test(line) ? await ask('note_line', { line }) : '';
      if (area.value !== was || area.selectionStart !== at || next === '') return;
      if (next === null) put(from, at, ''); else put(at, at, next);
      return;
    }
    offer();
  }

  /** While a link is being typed, the notes there are to link to. */
  async function offer() {
    const mine = ++looks, at = area.selectionStart, m = area.selectionEnd === at && LINK.exec(area.value.slice(Math.max(0, at - 200), at));
    if (!m) { links.hidden = true; return; }
    const typed = m[1].trim(), its = await ask('note_links', { typed, at: path });
    if (mine !== looks) return;
    const choose = write => () => {
      const end = area.value.slice(at).startsWith(']]') ? at + 2 : at;
      put(at - m[0].length, end, write.includes('/') ? `[[${write}|${write.split('/').at(-1)}]]` : `[[${write}]]`);          // (a path needn't be read)
      links.hidden = true;
    };
    const button = (says, write) => el('button', { type: 'button', onpointerdown: e => e.preventDefault(), onclick: choose(write) }, says);
    links.hidden = false;
    fill(links, its.map(x => button([named(x.name), x.write.includes('/') && el('span.small', {}, ` ${x.where}`)], x.write)), typed && !its.some(x => x.name.toLowerCase() === typed.toLowerCase()) && button(`New: ${typed}`, typed));
  }

  async function format(how) {
    let [a, b] = [area.selectionStart, area.selectionEnd];
    const was = area.value, from = was.lastIndexOf('\n', a - 1) + 1, to = (k => k < 0 ? was.length : k)(was.indexOf('\n', b)), text = was.slice(from, to);
    const its = await ask('note_format', { text, a: long(was.slice(from, a)), b: long(was.slice(from, b)), how });
    if (area.value !== was) return;
    [a, b] = [from + upTo(its.text, its.a), from + upTo(its.text, its.b)];
    put(from, to, its.text, a, b);
  }

  const tool = (says, about, does) => el('button', { type: 'button', 'aria-label': about, onpointerdown: e => e.preventDefault(), onclick: does }, says);
  const bar = el('div.n-bar', {}, TOOLS.map(([how, says, about]) => tool(says.cloneNode?.(true) ?? says, about, () => format(how))), tool('[[ ]]', 'A link to a note', () => { put(area.selectionStart, area.selectionEnd, '[['); offer(); }),
    tool(icon('undo'), 'Undo', () => { area.focus(); document.execCommand('undo'); later(); }), greekRow(area));
  const done = async () => { await save(); if (broken) return; if (state.fresh) app.swap({ at: 'note', path }); else app.leave(); };

  /** What's in it, at the beginning, and when another device has changed it while nothing new was written here. */
  async function again() {
    if (!app.ready || had !== null && area.value !== had) return;
    try {
      const its = await ask('note_text', { path });
      if (had !== null && area.value !== had) return;
      if (its.text !== area.value) area.value = its.text;
      const first = had === null;
      had = its.text;
      area.disabled = !its.sound;
      if (!its.sound) told.textContent = 'This file isn’t text that can be changed here.';
      if (first && its.sound) { area.focus(); area.setSelectionRange(had.length, had.length); }
    } catch (e) { app.say(e.message); }
  }
  again();
  return { title: name, whole: true, again, leave: save, page: [el('div.writes', {}, el('div.r-top', {}, el('button.icon', { 'aria-label': 'Done', onclick: done }, icon('back')), named(name, 'h1.r-where'), told, el('button.primary', { onclick: done }, 'Done')), area, links, bar)] };
}

// ---------------------------------------------------------------- the trash
export function notetrash() {
  const list = el('div'), again = async () => {
    if (!app.ready) return;
    try {
      const its = await ask('note_trash');
      fill(list, its.length ? [el('ul', {}, its.map(x => el('li.pack', {}, named(x.name, 'div.n-name'), el('p.small', {}, `${x.folder ? 'A folder' : x.graph ? 'A graph' : 'A note'}, deleted ${x.said}`),
        el('button', { onclick: e => doing(e.currentTarget, async () => { await ask('note_restore', { id: x.id }); app.wrote(); await again(); }) }, 'Put it back')))),
      el('button', { onclick: e => sure(e.currentTarget, b => doing(b, async () => { await ask('empty_notes_trash'); await again(); }), 'Delete all of it for good?') }, 'Empty the trash')] : el('p.lead', {}, 'There’s nothing in it.'));
      app.settled();
    } catch (e) { fill(list, app.trouble(e)); }
  };
  again();
  return { title: 'Trash', again, page: [app.top('Trash'), list] };
}
