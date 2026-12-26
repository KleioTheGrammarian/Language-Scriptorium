// Your cards outside a review: what's due, the decks, each card, the statistics and catching up.
import { app } from './app.js';
import { greekRow } from './greek.js';
import { el, fill, icon, kept, langOf } from './parts.js';
import { sure } from './packs.js';
import { ask } from './python.js';
import { cards, side } from './review.js';

const WHICH = { all: 'All', due: 'Due', new: 'New', struggling: 'Won’t stick', off: 'Off' };

/** A page that has to ask first: it's drawn when the answer is there. */
function asking(title, what, its, draw, more = {}) {
  const box = el('div', {}, el('p.small', {}, 'One moment…'));
  const again = async () => {
    if (!app.ready) return;
    try { fill(box, draw(await ask(what, its), again)); app.settled(); } catch (e) { fill(box, app.trouble(e)); }
  };
  again();
  return { title, page: [app.top(title), box], again, ...more };
}

// ---------------------------------------------------------------- what's due
const lasting = n => n > 90 ? `about ${Math.round(n / 60)} hours` : `about ${n} minute${n === 1 ? '' : 's'}`;

/** What there is to do today, for the first page and for Train. */
export function duty(day) {
  if (!day || !day.total) return null;
  const langs = day.langs.map(l => `${l.due} ${l.name}`).join(', '), out = [];
  if (day.due) {
    out.push(el('div.card.duty', {}, el('h2', {}, `${cards(day.due)} ${day.due === 1 ? 'is' : 'are'} due`),
      el('p', {}, [langs, lasting(day.minutes)].filter(Boolean).join(', ')),
      el('button.primary', { onclick: () => app.go({ at: 'review' }) }, 'Review')));
  } else {
    out.push(el('div.card.duty', {}, el('h2', {}, day.answered ? 'Done for today' : 'Nothing is due'),
      el('p', {}, day.answered ? `${cards(day.answered)} answered. ` : '', day.next && `The next one comes in ${day.next}.`),
      day.seen && el('button', { onclick: () => app.go({ at: 'review', seen: true }) }, 'Practise what you’ve seen')));
  }
  if (day.offer) {
    out.push(el('div.card', {}, el('h2', {}, `${cards(day.offer)} are waiting`), el('p', {}, 'That’s far more than on a usual day. You can spread them out.'),
      el('button', { onclick: () => app.go({ at: 'catchup' }) }, 'Spread them out')));
  } else if (day.catching) {
    out.push(el('div.card', {}, el('h2', {}, 'You’re catching up'), el('p', {}, `${cards(day.held)} can wait for another day.`), el('div.row', {},
      day.more > 0 && el('button', { onclick: async () => { app.setDay(await ask('catch_up', { more: true })); } }, `${day.more} more today`),
      el('button', { onclick: () => app.go({ at: 'catchup' }) }, 'Change it'))));
  }
  return out;
}

export function catchup() {
  let newToo = null;
  const long = days => days ? `about ${days} days` : 'more than two months';
  const page = asking('Catch up', 'ways', {}, function draw(its, again) {
    newToo ??= its.new_too;
    const start = async pace => { app.setDay(await ask('catch_up', { pace, new_too: newToo })); app.leave(); };
    return [el('p.lead', {}, `${cards(its.waiting)} ${its.waiting === 1 ? 'is' : 'are'} waiting. Choose how many to do a day, and the rest wait their turn. Nothing else `
      + 'about your cards changes, and you can stop at any time.'),
    el('ul.list', {}, its.ways.map(w => el('li', {}, el('button', { 'aria-pressed': String(w.pace === its.now), onclick: () => start(w.pace) },
      el('div', {}, `${w.pace} a day${w.pace === its.now ? ', as now' : ''}`), el('div.small', {}, long(w.days)))))),
    el('label.tick', {}, el('input', { type: 'checkbox', checked: newToo, onchange: async e => {
      newToo = e.target.checked;
      fill(e.target.closest('main').querySelector('div:not(.top)'), draw(await ask('ways', { new_too: newToo }), again));
    } }), 'Bring up new cards too'),
    el('p.small', {}, 'The days are a guess, if you do them every day.'),
    el('button', { onclick: async () => { app.setDay(await ask('catch_up')); app.leave(); } }, its.now ? 'Stop, and bring them all up' : 'Not now')];
  });
  return page;
}

// ---------------------------------------------------------------- the decks
export function train() {
  const top = app.top('Train', false), body = el('div');
  const draw = decks => fill(body, duty(app.day), app.day?.total ? [
    el('div.row.actions', {}, el('button', { onclick: () => app.go({ at: 'card' }) }, 'Add a card'),
      el('button', { onclick: () => app.go({ at: 'deck', deck: '' }) }, 'All cards'), el('button', { onclick: () => app.go({ at: 'stats' }) }, 'Statistics')),
    el('section', {}, el('h2', {}, 'Decks'), el('ul.list', {}, decks.map(deckRow))),
    el('p.small', {}, 'The exercises come later: sentences, forms, scansion, letters.')] : beginning());
  const again = async () => {
    if (!app.ready) { fill(body, el('p.small', {}, 'One moment…')); return; }
    try { await app.dayNow(); draw(await ask('decks')); app.settled(); } catch (e) { fill(body, app.trouble(e)); }
  };
  again();
  return { title: 'Train', page: [top, body], again };
}

const deckRow = d => el('li', {}, el('button.places', { style: { 'padding-left': `${d.depth * 1.1}rem` }, onclick: () => app.go({ at: 'deck', deck: d.deck }) },
  el('span', {}, el('div', { class: d.off ? 'dim' : null }, d.name), el('div.small', {}, d.off ? `Off · ${cards(d.total)}`
    : [d.due ? `${d.due} due` : '', d.new ? `${d.new} new` : '', cards(d.total)].filter(Boolean).join(' · '))), icon('on')));

/** For somebody who has no cards yet. */
function beginning() {
  const begin = deck => async () => { await ask('begin', { deck }); await app.dayNow(); app.go({ at: 'review' }); };
  return [el('p.lead', {}, 'Cards bring back each word just before you’d forget it.'),
    el('div.card', {}, el('h2', {}, 'Start with the commonest words'), el('p', {}, 'A thousand of each language, ten new ones a day.'), el('div.row', {},
      el('button.primary', { onclick: begin('Greek Top 1000') }, 'Greek'), el('button.primary', { onclick: begin('Latin Top 1000') }, 'Latin'))),
    el('div.card', {}, el('h2', {}, 'Or bring your cards from the computer'), el('p', {}, 'With everything you’ve learned already.'),
      el('button', { onclick: () => app.go({ at: 'copies' }) }, 'Open a copy')),
    el('button.plain', { onclick: () => app.go({ at: 'card' }) }, 'Or write your own')];
}

export function deck(state) {
  const list = el('div'), field = el('input', { type: 'search', 'aria-label': 'Find a card', placeholder: 'Find a card', autocomplete: 'off', autocapitalize: 'none',
    spellcheck: 'false', enterkeyhint: 'search', oninput: () => { clearTimeout(late); late = setTimeout(() => look(), 200); } });
  let late = 0, turn = 0, had = [];
  field.value = state.text ?? '';
  const which = el('div.choice.many', { role: 'group', 'aria-label': 'Which cards' }, Object.entries(WHICH).map(([k, name]) =>
    el('button', { 'data-which': k, onclick: () => { state.which = k; look(); } }, name)));
  const head = el('div'), title = state.deck ? state.deck.split('::').at(-1) : 'All cards';

  async function look(more = false) {
    const mine = ++turn;
    app.remember({ text: field.value, which: state.which ?? 'all' });
    for (const b of which.children) b.setAttribute('aria-pressed', String(b.dataset.which === (state.which ?? 'all')));
    try {
      const its = await ask('find', { text: field.value, deck: state.deck, which: state.which ?? 'all', start: more ? had.length : 0 });
      if (mine !== turn) return;
      had = more ? [...had, ...its.cards] : its.cards;
      fill(list, el('p.small', {}, cards(its.total)), el('ul.list', {}, had.map(c => el('li', {}, el('button.places', { onclick: () => app.go({ at: 'card', card: c.id }) },
        el('span', {}, el('div.word.one', { lang: langOf(c.front) }, c.front), el('div.small', {}, c.back)), el('span.small.when', {}, c.when))))),
      had.length < its.total && el('button', { onclick: () => look(true) }, 'Show more'));
    } catch (e) { fill(list, app.trouble(e)); }
  }

  async function drawHead(decks) {
    const d = decks.find(x => x.deck === state.deck);
    if (!d) { if (state.deck) app.leave(); return; }
    const again = async what => { drawHead(await what); app.dayNow(); }, n = d.off ? 0 : await ask('due', { deck: d.deck });
    fill(head, d.depth > 0 && el('p.small', {}, d.whole), el('div.row.actions', {},
      n > 0 && el('button.primary', { onclick: () => app.go({ at: 'review', deck: d.deck }) }, `Review ${n}`),
      d.total > d.new && !d.off && el('button', { onclick: () => app.go({ at: 'review', deck: d.deck, seen: true }) }, 'Practise'),
      el('button', { onclick: () => again(ask('pause', { deck: d.deck, on: !d.off })) }, d.off ? 'Turn on' : 'Turn off')),
    el('details.more', {}, el('summary', {}, 'Rename or delete'), el('div.row', {}, rename(d),
      el('button', { onclick: e => sure(e.target, async () => { await ask('delete_deck', { deck: d.deck }); await app.dayNow(); app.leave(); },
        `Delete ${cards(d.total)}?`) }, 'Delete the deck'))));
  }

  function rename(d) {
    const name = el('input', { type: 'text', 'aria-label': 'Its name', autocomplete: 'off' });
    name.value = d.deck;
    return [name, el('button', { onclick: async () => {
      const to = name.value.trim();
      if (!to || to === d.deck) return;
      await ask('rename', { deck: d.deck, name: to });
      app.swap({ at: 'deck', deck: to });
    } }, 'Rename')];
  }

  const again = async () => { if (app.ready) { if (state.deck) drawHead(await ask('decks')); await look(); app.settled(); } };
  again();
  return { title, page: [app.top(title), head, el('div.ask', {}, field, which), list], again };
}

// ---------------------------------------------------------------- one card
export function card(state) {
  const box = el('div'), title = state.card ? 'Card' : 'Add a card', KEYS = ['front', 'back', 'deck', 'hint'];
  const field = (name, says, lines) => {
    const f = lines ? el('textarea', { rows: lines, id: `f-${name}` }) : el('input', { type: 'text', id: `f-${name}`, autocomplete: 'off', list: name === 'deck' ? 'decks' : null });
    f.addEventListener('input', () => {
      app.remember({ [name]: f.value });
      if (!state.card) kept.set('draft', Object.fromEntries(KEYS.map(k => [k, state[k] ?? '']).concat([['unit', state.unit ?? '']])));
    });
    return [f, el('div.field', {}, el('label', { for: f.id }, says), f, lines && greekRow(f))];
  };

  function draw(its, decks) {
    const said = el('div', { role: 'status' }), draft = !state.card && state.front === undefined ? kept.get('draft', {}) : {};
    const [front, one] = field('front', 'Front', 2), [back, two] = field('back', 'Back', 3), [where, three] = field('deck', 'Deck'), [hint, four] = field('hint', 'Your own hint');
    Object.assign(state, { unit: state.unit ?? draft.unit });
    for (const [f, name, usual] of [[front, 'front', ''], [back, 'back', ''], [where, 'deck', kept.get('deck', 'My words')], [hint, 'hint', '']]) f.value = state[name] ?? draft[name] ?? its?.[name] ?? usual;
    const save = async sureOfIt => {
      const got = await ask('save', { front: front.value, back: back.value, deck: where.value, hint: hint.value, card: state.card ?? 0, unit: state.unit ?? '', sure: sureOfIt === true });
      if (got.trouble) { fill(said, el('p.wrong', {}, got.trouble)); return; }
      if (got.already) {
        const a = got.already;
        fill(said, el('p.note', {}, `You have one like this in ${a.deck}: ${a.front} / ${a.back}`), el('div.row', {}, el('button', { onclick: () => save(true) }, 'Add it all the same'),
          el('button', { onclick: () => app.swap({ at: 'card', card: a.id }) }, 'Go to that one')));
        return;
      }
      kept.set('deck', where.value);
      app.dayNow();
      if (state.card || state.unit) { app.leave(); return; }
      kept.set('draft', {});
      app.swap({ at: 'card', deck: where.value, front: '', saved: front.value.split('\n')[0] || 'the card' });
    };
    fill(box, state.saved && el('p.note', { role: 'status' }, `Saved: ${state.saved}`), its && !its.front && side(its, 'front'), one, its && its.images.back && side({ ...its, back: '' }, 'back'), two, three,
      el('datalist', { id: 'decks' }, decks.map(d => el('option', { value: d.deck }))), four, said,
      el('div.row.actions', {}, el('button.primary', { onclick: save }, state.card ? 'Save' : 'Add it')), its && about(its));
    if (!state.card && !front.value) front.focus({ preventScroll: true });
  }

  function about(its) {
    const act = what => async () => { await ask(what, { card: its.id }); app.dayNow(); show(); };
    const studied = its.state !== 'new';
    return [el('section', {}, el('h2', {}, its.when === 'off' ? 'It’s turned off' : its.when === 'new' ? 'You haven’t studied it yet' : its.when === 'due' ? 'It’s due' : `It comes up ${its.when}`),
      studied && el('p.small', {}, [its.chance !== null && `You’d remember it now with a chance of ${its.chance} %.`, its.lapses > 0 && ` Forgotten ${its.lapses} time${its.lapses === 1 ? '' : 's'}.`].filter(Boolean).join('')),
      its.gap && el('p.small', {}, 'On your computer it’s shown as a sentence with its word missing. Here it’s as it’s written, until the texts are here too.')),
    el('div.row.actions', {}, el('button', { onclick: async () => { await ask('turn', { card: its.id, off: !its.off }); app.dayNow(); show(); } }, its.off ? 'Turn it on' : 'Turn it off'),
      studied && el('button', { onclick: act('forget') }, 'I’ve forgotten it'), studied && el('button', { onclick: e => sure(e.target, act('reset'), 'Make it new?') }, 'Start it again'),
      el('button', { onclick: e => sure(e.target, async () => { await ask('delete', { card: its.id }); app.dayNow(); app.leave(); }) }, 'Delete')),
    its.history.length > 0 && el('section', {}, el('h2', {}, 'Your answers'), el('ul.answers', {}, its.history.map(h => el('li', {}, el('span', { 'data-rating': h.rating }, h.marked ? '–' : h.rating),
      el('span', {}, h.when), el('span.small', {}, h.marked ? 'marked as forgotten' : [h.band, h.gap && `, back in ${h.gap}`])))))];
  }

  async function show() {
    if (!app.ready) { fill(box, el('p.small', {}, 'One moment…')); return; }
    try {
      const [its, decks] = [state.card ? await ask('card', { card: state.card }) : null, await ask('decks')];
      if (state.card && !its) { fill(box, el('p.lead', {}, 'This card is gone.')); return; }
      draw(its, decks);
      app.settled();
    } catch (e) { fill(box, app.trouble(e)); }
  }
  show();
  return { title, page: [app.top(title), box], again: () => { if (!box.querySelector('textarea')) show(); } };
}

// ---------------------------------------------------------------- the statistics
export function stats() {
  const bars = (its, about, says) => {
    const most = Math.max(1, ...its.map(x => x.n)), told = el('p.small', { role: 'status' }, about);
    return el('figure.bars', {}, el('div.plot', {}, its.map(x => el('button', { 'aria-label': says(x), title: says(x), onclick: () => fill(told, says(x)) },
      el('span', { style: { height: `${100 * x.n / most}%` } })))), told);
  };
  return asking('Statistics', 'statistics', {}, its => {
    const known = its.recall === null ? '–' : `${its.recall} %`;
    const tile = (n, says) => el('div', {}, el('b', {}, typeof n === 'number' ? n.toLocaleString('en') : n), el('span.small', {}, says));
    return [el('div.tiles', {}, tile(its.reviewed_today, 'answers today'), tile(its.streak, its.streak === 1 ? 'day in a row' : 'days in a row'), tile(known, `remembered, of ${its.recall_n.toLocaleString('en')} in 30 days. You aim for ${its.aim} %`)),
      el('section', {}, el('h2', {}, 'Answers a day'), bars(its.days.map(d => ({ n: d.answers, day: d.day })), 'The last 30 days. Tap one for its number.', x => `${x.day}: ${x.n}`)),
      el('section', {}, el('h2', {}, 'Cards coming up'), bars(its.forecast.map((n, i) => ({ n, day: i ? i === 1 ? 'Tomorrow' : `In ${i} days` : 'Today' })), 'The next 14 days, without new ones.', x => `${x.day}: ${x.n}`)),
      el('section', {}, el('h2', {}, 'Your cards'), el('div.tiles', {}, tile(its.review, 'learned'), tile(its.learning, 'being learned'), tile(its.new, 'not started')))];
  });
}

// ---------------------------------------------------------------- how cards come up
export function rules() {
  return asking('Cards', 'settings', {}, function draw(its) {
    const set = (name, value, lang = '') => async e => { const now = await ask('set', { name, value, lang }); fill(e.target.closest('.rules'), draw(now)); app.dayNow(); };
    const steps = (name, says, by, about, value = its[name], lang = '') => el('div.setting.steps', {}, el('span', {}, says, about && el('div.small', {}, about)),
      el('button', { 'aria-label': `${says}: fewer`, onclick: set(name, value - by, lang) }, '−'), el('b', {}, value), el('button', { 'aria-label': `${says}: more`, onclick: set(name, value + by, lang) }, '+'));
    const tick = (on, says, about, change) => el('label.tick', {}, el('input', { type: 'checkbox', checked: on, onchange: change }), el('span', {}, says, about && el('div.small', {}, about)));
    return el('div.rules', {}, its.limits.length ? its.limits.map(l => steps('new_per_day', `New cards a day, ${l.name}`, 1, '', l.new, l.lang)) : steps('new_per_day', 'New cards a day', 1),
      steps('retention', 'Aim to remember', 1, 'Percent of the cards that come up. More means more reviews.'), steps('popup_minutes', 'A forgotten card is back in', 5, 'Minutes'),
      tick(!!its.type_answers, 'Type the answers', 'What you type is checked, and a rating suggested.', e => set('type_answers', e.target.checked ? 1 : 0)(e)),
      !!its.type_answers && tick(!!its.type_accents, 'Accents and breathings count', '', e => set('type_accents', e.target.checked ? 1 : 0)(e)),
      tick(kept.get('numbers', false), 'Rate from 1 to 10', 'As on the computer, in place of the four buttons. (Each of the four can be held for its numbers, too.)', e => kept.set('numbers', e.target.checked)));
  });
}
