// The phone app, used as somebody would, in a frame of the page of tests: with small dictionaries (tests/phone_data.py), but with
// everything else as it's published. Each test goes on where the one before it stopped.
const frame = document.createElement('iframe');
frame.style.cssText = 'width: 390px; height: 800px';
const pause = ms => new Promise(done => setTimeout(done, ms));
const $ = what => frame.contentDocument.querySelector(what), all = what => [...frame.contentDocument.querySelectorAll(what)];
const said = () => $('#page')?.innerText ?? '';

async function until(about, fn, seconds = 20) {
  for (let t = performance.now(); performance.now() - t < seconds * 1000; await pause(50)) { let its; try { its = fn(); } catch { its = false; } if (its) return its; }
  throw new Error(`${about}: not after ${seconds} seconds. The page says: ${$('#status')?.innerText} / ${said().slice(0, 500)}`);
}

function same(a, b, about = '') { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${about} ${JSON.stringify(a)} isn't ${JSON.stringify(b)}`); }

async function open() {
  const came = new Promise(done => frame.addEventListener('load', done, { once: true }));
  if (frame.isConnected) frame.contentWindow.location.reload();
  else { frame.src = '/app/'; document.body.append(frame); }
  await came;
}

async function type(text) {
  const field = await until('the search', () => $('input'));
  field.value = text;
  field.dispatchEvent(new Event('input'));
}

async function find(text) {
  const field = await until('the search', () => $('input[type=search]'));
  field.value = text;
  field.dispatchEvent(new Event('input'));
}

const click = async (about, fn) => (await until(about, fn)).click();
const button = text => all('button').find(b => b.innerText.includes(text));
const fonts = () => [...frame.contentDocument.fonts].map(f => `${f.family} ${f.weight} ${f.style} ${f.status}`).sort();
/** Something is done on a computer beside the phone, or with its Dropbox (dropbox.py). */
const desk = (does, its = {}) => fetch('/desk/app', { method: 'POST', body: JSON.stringify({ does, ...its }) }).then(r => r.json());
const give = (field, file) => { const its = new DataTransfer(); its.items.add(file); field.files = its.files; field.dispatchEvent(new Event('change')); };
/** What's done now has been put together with what's in Dropbox. trouble: something will be said of it. */
async function stepped(trouble = false) {
  await click('do it now', () => button('Do it now') && !button('Do it now').disabled && button('Do it now'));
  await until('that it begins', () => button('Do it now').disabled || $('[role=status] .note'));
  await until('that it is done', () => button('Do it now') && !button('Do it now').disabled && !$('main [role=status] .note:not(.wrong)'));
  if (!trouble) same($('main .wrong')?.innerText, undefined);
}

const button_ = text => all('a.button').find(a => a.innerText === text);
let androids;                                          // the made-up Android app of these tests
/** Train shows as many cards in the two decks. */
async function decks(greek, mine) {
  await click('Train', () => $('[data-tab=train]'));
  await until(`${greek} and ${mine} cards`, () => new RegExp(`\\nGreek\\s[^\\n]*\\b${greek} cards?\\s+My words\\s[^\\n]*\\b${mine} cards?(\\s|$)`).test(said()));
}

export const tests = {
  async 'it starts, and offers the dictionaries'() {
    await open();
    await until('the first page', () => all('[data-packs]').length === 2, 90);
    same(all('#tabs button').map(b => b.innerText), ['Today', 'Read', 'Train', 'Notes', 'More']);
  },

  async 'a dictionary is downloaded and used'() {
    await click('the button', () => button('Download Greek'));
    await click('the search', () => $('.opens'));
    await type('menin');
    await until('what it is a form of', () => /μῆνις\s+μῆνιν is a form of it/.test(said()));
    await click('the first', () => $('.list button'));
    await until('the entry', () => $('.entry'));
    same($('h1').innerText, 'μῆνις');
    same(said().includes('Il. 1.1, cf. μῆνιν ἄειδε'), true, said());
    same([$('.entry .g').lang, $('.entry .tr').lang, $('.entry .b').lang], ['grc', '', '']);
  },

  async 'back is where it was'() {
    frame.contentWindow.history.back();
    await until('the search again', () => $('input')?.value === 'menin' && $('.list button'));
    await type('logos');
    await click('λόγος', () => $('.list .word')?.innerText === 'λόγος' && $('.list button'));
    await until('its meanings', () => all('.sense').length === 4);
    same(all('.sense > .n').map(n => n.innerText), ['I.', '1.', 'II.']);
    await click('its family', () => button('Family and use'));
    await until('its relatives', () => /It comes from\s+λέγω/.test(said()) && /λογίζομαι/.test(said()) && /None of them has it/.test(said()));
    $('[aria-label=Back]').click();
    await until('the entry again', () => $('.entry'));
  },

  async 'a card is made from it, and answered'() {
    await click('make one', () => button('Make a card'));
    await until('its two sides', () => $('#f-front')?.value.includes('λόγος') && $('#f-back').value);
    $('#f-back').value = 'word';
    await click('add it', () => button('Add it'));
    await until('back at the entry', () => $('.entry'));
    await click('Train', () => $('[data-tab=train]'));
    await click('review', () => $('.duty button.primary'));
    await until('the question', () => $('.r-front'));
    same([$('.r-back'), all('.rate').length], [null, 0]);
    await click('the answer', () => button('Show answer'));
    same([$('.r-back').innerText, all('.rate').map(b => b.innerText.split('\n')[0])], ['word', ['Forgot', 'Hard', 'Good', 'Easy']]);
    all('.rate')[2].click();
    await until('the end', () => /You answered 1 card and knew all of them/.test($('.review').innerText));
    await click('undo', () => button('Undo'));
    await until('the ratings again', () => all('.rate').length === 4);
    all('.rate')[0].click();
    await until('the end again', () => /knew 0/.test($('.review').innerText));
    await click('close', () => button('Close'));
    await until('Train', () => /1 card answered/.test(said()));
  },

  async 'a copy is made, and opened again'() {
    await click('More', () => $('[data-tab=more]'));
    await click('Copies', () => button('Copies of your cards'));
    await click('make one', () => button('Make a copy'));
    const link = await until('the file', () => $('a[download]'));
    same(/^cards-\d{8}-\d{6}\.db$/.test(link.download), true, link.download);
    const blob = await (await fetch(link.href)).blob(), field = $('input[type=file]'), its = new DataTransfer();
    its.items.add(new File([blob], 'cards.db'));
    field.files = its.files;
    field.dispatchEvent(new Event('change'));
    await until('what is in it', () => /It has 1 card and 1 answer/.test(said()));
    await click('use it', () => button('Replace the cards here'));
    await click('really', () => button('Really replace them?'));
    await until('Train', () => /1 card answered/.test(said()));
  },

  async 'a file is carried to a computer, and one back'() {
    await desk('card', { front: 'ἡ ὁδός', back: 'way' });
    await click('More', () => $('[data-tab=more]'));
    await click('Phone and computer', () => button('Phone and computer'));
    await until('what it would be called', () => $('#t-name')?.value === 'Phone');
    await click('make a file', () => button('Make a file for your computer'));
    const link = await until('the file', () => $('a[download]')), bytes = new Uint8Array(await (await fetch(link.href)).arrayBuffer());
    same(/^Scriptorium, Phone .+\.zip$/.test(link.download), true, link.download);
    await desk('round');
    same(await desk('open', { data: btoa(String.fromCharCode(...bytes)) }), ['Phone']);
    same((await desk('round')).others, ['Phone']);
    same((await desk('cards')).map(c => c[1]), ['way', 'word']);
    const its = Uint8Array.from(atob(await desk('file')), c => c.charCodeAt(0));
    await until('it is on', () => /It’s on. No computer has joined yet/.test(said()));
    give($('input[type=file]'), new File([its.slice(0, its.length - 200)], 'broken.zip'));
    await until('that one is broken', () => /That isn’t a file that Scriptorium made to carry over, or it’s damaged/.test(said()));
    give($('input[type=file]'), new File([its], 'its.zip'));
    await until('both the same', () => /In step with Desk/.test(said()) && /What’s on Desk is here now/.test(said()));
    await decks(1, 1);
    await click('More', () => $('[data-tab=more]'));
    await click('Phone and computer', () => button('Phone and computer'));
    await click('stop', () => button('Stop keeping in step'));
    await click('really', () => button('Really stop?'));
    await until('that it is off', () => $('#t-name'));
  },

  async 'signing in to Dropbox, and both are the same'() {
    await desk('card', { front: 'ὁ ἵππος', back: 'horse' });
    await desk('round');
    await click('connect', () => button('Connect Dropbox'));
    await until('back from Dropbox, with all that is there', () => /Put this phone and Desk together\?/.test(said()), 90);
    same(frame.contentWindow.location.search, '');
    same($('.table').innerText.split('\n').filter(x => x.trim()).slice(3, 7), ['Cards', '2', '3', '3'], $('.table').innerText);
    await click('together', () => button('Put them together'));
    await until('in step', () => /In step with Desk/.test(said()) && /It’s connected/.test(said()) && !button('Do it now').disabled);
    same($('main .wrong')?.innerText, undefined);
    same((await desk('round')).others, ['Phone']);
    same((await desk('files')).filter(f => /Phone-.*index/.test(f)).length, 1);
  },

  async 'or through a folder, which another app keeps the same'() {
    const its = frame.contentWindow, root = await its.navigator.storage.getDirectory(), folder = await root.getDirectoryHandle('chosen folder', { create: true });
    /** What such an app does: the folder on the computer (which is Dropbox's here) and the phone's come to the same. */
    const carry = async (up = false) => {
      if (up) {
        const files = {}, walk = async (dir, path) => { for await (const [name, x] of dir.entries()) if (x.kind === 'directory') await walk(x, `${path}/${name}`); else files[`${path}/${name}`] = btoa(String.fromCharCode(...new Uint8Array(await (await x.getFile()).arrayBuffer()))); };
        await walk(folder, '');
        await desk('put', { files });
      } else for (const [path, data] of Object.entries(await desk('read'))) {
        let to = folder;
        const names = path.split('/').filter(Boolean), last = names.pop();
        for (const n of names) to = await to.getDirectoryHandle(n, { create: true });
        const w = await (await to.getFileHandle(last, { create: true })).createWritable();
        await w.write(Uint8Array.from(atob(data), c => c.charCodeAt(0)));
        await w.close();
      }
    };
    await click('More', () => $('[data-tab=more]'));
    await click('Phone and computer', () => button('Phone and computer'));
    await click('disconnect', () => button('Disconnect'));
    await click('really', () => button('Really disconnect?'));
    await desk('card', { front: 'ἡ νῆσος', back: 'island' });
    await desk('round');
    await carry();
    its.showDirectoryPicker = async () => folder;
    await click('choose it', () => button('Choose the folder'));
    await until('in step', () => /In step with Desk/.test(said()) && /“chosen folder”/.test(said()) && !button('Do it now').disabled && !$('main [role=status] .note'));
    await decks(3, 1);
    await click('a card of somebody’s own', () => button('Add a card'));
    await until('its two sides', () => $('#f-front') && $('#f-back'));
    [$('#f-front').value, $('#f-back').value] = ['ὁ ποταμός', 'river'];
    await click('add it', () => button('Add it'));
    await until('that it is saved', () => /Saved: ὁ ποταμός/.test(said()));
    await click('More', () => $('[data-tab=more]'));
    await click('Phone and computer', () => button('Phone and computer'));
    await stepped();
    await carry(true);
    await desk('round');
    same((await desk('cards')).map(c => c[1]).sort(), ['horse', 'island', 'river', 'way', 'word']);
    await open();
    await click('More', () => $('[data-tab=more]'));
    await click('Phone and computer', () => button('Phone and computer'));
    await until('that it still knows the folder', () => /“chosen folder”/.test(said()), 60);
    await click('stop', () => button('Don’t use it any more'));
    await click('really', () => button('Really stop using it?'));
    await click('Dropbox again', () => button('Connect Dropbox'));
    await until('back, and in step', () => /In step with Desk/.test(said()) && /It’s connected/.test(said()), 90);
    for (const front of ['ἡ νῆσος', 'ὁ ποταμός']) await desk('delete', { front });
    await desk('round');
    await stepped();
    await decks(2, 1);
  },

  async 'what is done on the one comes to the other'() {
    await click('Train', () => $('[data-tab=train]'));
    await click('a card of somebody’s own', () => button('Add a card'));
    await until('its two sides', () => $('#f-front') && $('#f-back'));
    [$('#f-front').value, $('#f-back').value] = ['ἡ θάλαττα', 'sea'];
    await click('add it', () => button('Add it'));
    await until('that it is saved', () => /Saved: ἡ θάλαττα/.test(said()));
    await desk('change', { front: 'ἡ ὁδός', back: 'road' });
    await desk('round');
    await click('More', () => $('[data-tab=more]'));
    await click('Phone and computer', () => button('Phone and computer'));
    await stepped();
    await desk('round');
    same((await desk('cards')).map(c => c[1]).sort(), ['horse', 'road', 'sea', 'word']);
    await decks(2, 2);
  },

  async 'when Dropbox is slow, half there or not there'() {
    await desk('card', { front: 'ὁ δῆμος', back: 'people' });
    await desk('round');
    await desk('hide');
    await click('More', () => $('[data-tab=more]'));
    await click('Phone and computer', () => button('Phone and computer'));
    await stepped();
    await until('that it waits', () => /Not everything from Desk has arrived yet/.test(said()));
    await desk('show');
    await desk('fail', { what: 'files/download', status: 429, times: 2, headers: { 'Retry-After': '1' } });
    await desk('fail', { what: 'files/upload', status: 401, times: 1, said: 'expired_access_token/' });
    await stepped();
    await until('that all is there', () => /In step with Desk/.test(said()) && !/Not everything/.test(said()));
    await desk('fail', { what: 'files/list_folder/continue', status: 409, times: 1, said: 'reset/' });
    await stepped();
    await desk('forget');
    await desk('fail', { what: 'files/list_folder/continue', status: 401, times: 1, said: 'invalid_access_token/' });
    await stepped(true).catch(() => {});
    await until('that somebody has to sign in again', () => button('Connect Dropbox') && /Sign in once more/.test(said()));
    await click('Today', () => $('[data-tab=today]'));
    await until('that it is said there too', () => /This phone isn’t in step with your computer/.test(said()) && /Dropbox wants you to sign in again/.test(said()));
    await click('look at it', () => button('Look at it'));
    await click('again', () => button('Connect Dropbox'));
    await until('back, and in step', () => /In step with Desk/.test(said()) && /It’s connected/.test(said()), 90);
    await decks(3, 2);
    await click('Today', () => $('[data-tab=today]'));
    await until('today', () => /Review/.test(said()));
    same(/isn’t in step/.test(said()), false);
  },

  async 'notes come from the computer, and are read'() {
    await click('Notes', () => $('[data-tab=notes]'));
    await until('that there are none', () => /Write down what you want to keep/.test(said()) && button('New note'));
    await desk('write', { path: 'Epic.canvas', text: JSON.stringify({ nodes: [{ id: 'a', type: 'text', x: 0, y: 0, width: 260, height: 60, text: 'Epic poets, and ὁ λόγος' },
      { id: 'b', type: 'file', x: 0, y: 200, width: 400, height: 320, file: 'Homer/Iliad.md' }], edges: [{ id: 'e', fromNode: 'a', toNode: 'b', label: 'the first' }] }) });
    await desk('write', { path: 'Homer/Iliad.md', text: '# Iliad\n\nIt’s about **ὁ λόγος** of [[Nobody]].\n- [ ] read it\n- [ ] and again\n\n#homer' });
    await desk('round');
    await click('More', () => $('[data-tab=more]'));
    await click('Phone and computer', () => button('Phone and computer'));
    await stepped();
    await click('Notes', () => $('[data-tab=notes]'));
    await until('all that came', () => all('.list .n-name').map(x => x.innerText).join() === 'Homer,Epic');
    await click('the folder', () => button('Homer'));
    await click('the note', () => all('.list button').find(b => /^Iliad/.test(b.innerText)));
    await until('it, once with its name', () => $('.m strong') && /It’s about/.test(said()) && said().match(/Iliad/g).length === 1);
    await click('a box to tick', () => all('.m input')[1]);
    await until('that it is ticked', () => all('.m input').map(x => x.checked).join() === 'false,true' && $('.m-done'));
    $('.m strong [lang=grc]').scrollIntoView({ block: 'center', behavior: 'instant' });
    const r = $('.m strong [lang=grc]').getBoundingClientRect();
    $('.m strong [lang=grc]').dispatchEvent(new frame.contentWindow.MouseEvent('click', { bubbles: true, clientX: r.right - 6, clientY: r.top + r.height / 2 }));
    await until('the word', () => /λόγος/.test($('.sheet .r-form')?.innerText) && button('Dictionary'));
    await click('its entry', () => button('Dictionary'));
    await until('it', () => $('.sheet .entry'));
    frame.contentWindow.history.back();
    await until('that the sheet is closed', () => $('.sheet').hidden && $('.m strong'));
    await click('a tag', () => $('.m .m-tag'));
    await until('what has it', () => $('input[type=search]').value === '#homer' && all('.list button').length === 1);
  },

  async 'one is written, and is on the computer’s graph'() {
    await click('Notes', () => $('[data-tab=notes]'));
    await find('');
    await click('a new one', () => button('New note'));
    await until('its name', () => $('.sheet input'));
    $('.sheet input').value = 'Vergil';
    await click('write it', () => button('Write it'));
    const area = await until('the page to write on', () => $('.n-text:not(:disabled)')), put = (text, how = 'insertText') => { area.setRangeText(text, area.selectionStart, area.selectionEnd, 'end'); area.dispatchEvent(new frame.contentWindow.InputEvent('input', { inputType: how, bubbles: true })); };
    put('- arma');
    put('\n', 'insertLineBreak');
    await until('the next item', () => area.value === '- arma\n- ');
    put('virumque\n\nAfter [[ili');
    await click('the note to link to', () => all('.n-links button').find(b => b.innerText.trim() === 'Iliad'));
    same(area.value, '- arma\n- virumque\n\nAfter [[Iliad]]');
    area.setSelectionRange(2, 6);
    await click('bold', () => $('[aria-label=Bold]'));
    await until('it', () => area.value.startsWith('- **arma**\n'));
    await until('that it is saved', () => $('.writes [role=status]').innerText === 'Saved');
    area.setSelectionRange(area.value.length, area.value.length);
    put(' cano');
    frame.contentWindow.history.back();                // (what isn't saved yet is, as somebody leaves)
    await until('the list', () => button('New note'));
    await click('it', () => all('.list button').find(b => /^Vergil/.test(b.innerText)));
    await until('all of it', () => $('.m strong')?.innerText === 'arma' && /After Iliad cano/.test(said()));
    await click('on a graph', () => button('Put it on a graph'));
    await click('which', () => all('.sheet .menu button').find(b => b.innerText.trim() === 'Epic'));
    await click('there', () => button('Go there'));
    await until('three boxes, one chosen', () => all('.g-box').length === 3 && $('.g-note.on .g-head')?.innerText === 'Vergil');
    await click('back', () => $('.graph .r-top [aria-label=Back]'));
    await click('More', () => !$('.graph') && $('.m') && $('[data-tab=more]'));
    await click('Phone and computer', () => button('Phone and computer'));
    await stepped();
    await desk('round');
    const its = await desk('notes');
    same(its['Vergil.md'], '- **arma**\n- virumque\n\nAfter [[Iliad]] cano');
    same(JSON.parse(its['Epic.canvas']).nodes.map(n => n.file ?? n.text), ['Epic poets, and ὁ λόγος', 'Homer/Iliad.md', 'Vergil.md']);
    same(/\[ \] read it\n- \[x\] and again/.test(its['Homer/Iliad.md']), true);
  },

  async 'a graph is gone about in, and changed'() {
    await click('Notes', () => $('[data-tab=notes]'));
    await click('it', () => all('.list button').find(b => /^Epic/.test(b.innerText)));
    await until('it', () => all('.g-box').length === 3 && all('.g-lines g').length === 1);
    const { PointerEvent } = frame.contentWindow, view = $('.g-view'), k = () => +$('.g-world').dataset.k;
    view.setPointerCapture = () => {};
    const finger = (type, x, y, on = view, id = 1) => on.dispatchEvent(new PointerEvent(type, { pointerId: id, clientX: x, clientY: y, bubbles: true, cancelable: true }));
    const middle = node => { const r = node.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; };
    const tap = node => { finger('pointerdown', ...middle(node), node); finger('pointerup', ...middle(node)); };
    await click('all of it', () => $('[aria-label="See all of it"]'));
    await pause(400);
    const far = k();
    finger('pointerdown', 150, 400); finger('pointerdown', 250, 400, view, 2);
    finger('pointermove', 100, 400); finger('pointermove', 300, 400, view, 2);
    finger('pointerup', 100, 400); finger('pointerup', 300, 400, view, 2);
    same(Math.abs(k() / far - 2) < .01, true, `${far} ${k()}`);
    await click('all of it', () => $('[aria-label="See all of it"]'));
    await until('that', () => Math.abs(k() - far) < .001);
    const text = () => all('.g-text')[0], was = text().style.left;
    tap(text());
    await until('what is in it', () => /Epic poets/.test($('.sheet .m')?.innerText) && button('Change') && text().classList.contains('on'));
    const [x, y] = middle(text()), line = $('.g-lines path').getAttribute('d');
    finger('pointerdown', x, y, text());
    for (const by of [10, 20, 30]) finger('pointermove', x + by, y);
    await until('that the line follows', () => $('.g-lines path').getAttribute('d') !== line);
    finger('pointerup', x + 30, y);
    await until('that it is there', () => text().style.left !== was && !text().style.transform);
    same(Math.abs(parseFloat(text().style.left) - 30 / k()) <= 1, true, `${text().style.left} at ${k()}`);
    await click('change it', () => button('Change'));
    await until('its text', () => $('.sheet textarea')?.value === 'Epic poets, and ὁ λόγος');
    $('.sheet textarea').value = 'Poets\n- of Greece\n- of Rome\n- and others\n- and more\n- and still more';
    await click('that', () => button('Change it'));
    await until('it', () => /and still more/.test(text().innerText) && parseFloat(text().style.height) > 100 && $('.sheet').hidden);
    tap(text());
    await click('a line from it', () => button('Draw a line'));
    await until('which', () => /Tap the box/.test($('.g-told').innerText));
    tap(all('.g-note')[1]);
    await until('it', () => all('.g-lines g').length === 2 && $('.sheet input') && button('Write it'));
    $('.sheet input').value = 'and he';
    await click('what it says', () => button('Write it'));
    await until('that', () => all('.g-label').map(x => x.innerText || x.textContent).sort().join() === 'and he,the first');
    await click('one more', () => $('[aria-label="Put something on it"]'));
    await click('a heading', () => all('.sheet .menu button').find(b => b.innerText.trim() === 'A heading'));
    $('.sheet input').value = 'The epic';
    await click('there', () => button('Put it there'));
    await until('it, chosen', () => $('.g-heading.on')?.innerText === 'The epic');
    await click('undo', () => $('[aria-label=Undo]:not(:disabled)'));
    await until('that it is gone', () => !$('.g-heading'));
    tap(all('.g-note')[0]);
    await click('take it off', () => button('Take it off'));
    await until('that it is', () => all('.g-box').length === 2 && all('.g-lines g').length === 1 && /The note is still in its folder/.test($('.g-told').innerText));
    // it's what its file says, and comes back so
    await click('back', () => $('.graph .r-top [aria-label=Back]'));
    await click('it', () => !$('.graph') && all('.list button').find(b => /^Epic/.test(b.innerText)));
    await until('the same', () => all('.g-box').length === 2 && all('.g-label').length === 1 && /of Rome/.test(text().textContent));
    await click('back', () => $('.graph .r-top [aria-label=Back]'));
    await until('the list', () => !$('.graph') && button('New note'));
  },

  async 'a note changed on both is there twice, and one deleted can be put back'() {
    await click('it', () => all('.list button').find(b => /^Vergil/.test(b.innerText)));
    await click('write in it', () => button('Write in it'));
    const area = await until('it', () => $('.n-text:not(:disabled)'));
    area.value = 'mine';
    area.dispatchEvent(new Event('input'));
    await desk('write', { path: 'Vergil.md', text: 'from the desk' });
    await desk('round');
    await click('done', () => button('Done'));
    await until('it', () => $('.m')?.innerText.trim() === 'mine');
    await click('More', () => $('[data-tab=more]'));
    await click('Phone and computer', () => button('Phone and computer'));
    await stepped();
    await until('that it is said', () => /“Vergil” was changed on (Desk|Phone) too.*Both are kept/.test($('#status').innerText));
    await click('close', () => $('#status button'));
    await click('Notes', () => $('[data-tab=notes]'));
    const both = () => all('.list button').filter(b => /^Vergil/.test(b.innerText));
    await until('two', () => both().length === 2);
    both().find(b => /\(/.test(b.innerText)).click();
    await click('more', () => $('.m .m-p') && $('.top [aria-label=More]'));
    await click('delete it', () => button('Delete it'));
    await until('one', () => both().length === 1 && /is in the trash/.test($('#status').innerText));
    await click('the trash', () => button('In the trash: 1'));
    await click('put it back', () => button('Put it back'));
    await until('that nothing is in it', () => /There’s nothing in it/.test(said()));
    await click('back', () => $('[aria-label=Back]'));
    await until('two again', () => both().length === 2);
    await click('close', () => $('#status button'));
    await click('Today', () => $('[data-tab=today]'));
  },

  async 'a graph and a word without a finger, as with a screen reader'() {
    const active = () => frame.contentDocument.activeElement, heard = () => $('#heard').textContent;
    await click('Notes', () => $('[data-tab=notes]'));
    await click('the graph', () => all('.list button').find(b => /^Epic/.test(b.innerText)));
    await until('it, with the focus on its name', () => all('.g-box').length === 2 && active().innerText === 'Epic');
    await click('what can be done', () => $('[aria-label=More]'));
    await until('the list, and where the focus is', () => active().matches('.sheet h2'));
    await click('all of it in a list', () => button('Everything on it'));
    await until('its boxes', () => all('.sheet .menu button').length === 2 && /Poets/.test(said()));
    all('.sheet .menu button').find(b => /Poets/.test(b.innerText)).click();
    await click('its lines', () => $('.sheet summary'));
    await click('the one to Vergil', () => all('.sheet .menu button').find(b => /^To Vergil/.test(b.innerText)));
    await until('it, between two boxes', () => /From Poets.* to Vergil/.test($('.sheet').innerText));
    await click('there', () => button('Where it goes'));
    await until('Vergil', () => $('.g-note.on') && active().innerText === 'Vergil');
    const was = $('.g-note').style.left;
    await click('moved without a finger', () => $('[aria-label="Move it right"]'));
    await until('that', () => $('.g-note').style.left !== was);
    await click('close', () => $('.sheet [aria-label=Close]'));
    await until('the focus where it was', () => active() !== frame.contentDocument.body);
    all('.g-text')[0].click();                          // (as a screen reader presses it: no finger is anywhere)
    await until('what is in it', () => /of Rome/.test($('.sheet .m')?.innerText ?? ''));
    await click('undo', () => $('[aria-label=Undo]:not(:disabled)'));
    await until('that it is back', () => $('.g-note').style.left === was);
    await click('close', () => $('.sheet [aria-label=Close]'));
    await until('that', () => $('.sheet').hidden);
    await pause(150);
    await click('back', () => $('.graph .r-top [aria-label=Back]'));
    await click('a note', () => !$('.graph') && all('.list button').find(b => /^Homer/.test(b.innerText)));
    await click('it', () => all('.list button').find(b => /^Iliad/.test(b.innerText)));
    await click('its words in a list', () => button('Its Greek and Latin words'));
    await click('one', () => all('.sheet .menu button').find(b => /λόγος/.test(b.innerText)));
    await until('it', () => /λόγος/.test($('.sheet .r-form')?.innerText) && active().matches('.r-form'));
    await click('Today', () => $('[data-tab=today]'));
  },

  async 'an answer goes there when the reviewing is over'() {
    await desk('asked');
    await click('review', () => $('.duty button.primary'));
    await click('the answer', () => button('Show answer'));
    const front = $('.r-front').innerText;
    all('.rate')[3].click();
    await until('the next one, or the end', () => $('.r-front')?.innerText !== front || /You answered/.test($('.review').innerText));
    same((await desk('asked')).length, 0, 'not while cards are up:');
    await click('close', () => button('Close') ?? $('.review [aria-label=Close]') ?? $('.review [aria-label="Stop reviewing"]'));
    let sent = false;
    for (let k = 0; k < 40 && !sent; k++) { await pause(250); sent = (await desk('asked')).some(x => x.startsWith('files/upload')); }
    same(sent, true, 'it was sent:');
    await desk('round');
    same((await desk('cards')).some(c => c[0] === front && c[3] > 0), true, JSON.stringify(await desk('cards')));
  },

  async 'in the Android app it can remind you'() {
    const its = frame.contentWindow, { port1: android, port2 } = new its.MessageChannel(), said_ = [];
    await click('More', () => $('[data-tab=more]'));
    await until('its list', () => button('Phone and computer'));
    its.postMessage('', '*', [new MessageChannel().port2]);
    await pause(200);
    same(!!button('Pop-ups'), false, 'another page said it is that app');
    android.onmessage = e => said_.push(JSON.parse(e.data));
    its.dispatchEvent(new its.MessageEvent('message', { data: '', ports: [port2] }));       // (as Chrome does)
    await until('how many cards there will be', () => said_.length);
    same(said_[0].cards, '', 'the pop-ups are off:');
    const { due } = said_[0];
    same([due.length > 40, due.every(([t, n], k) => n >= 0 && (!k || t > due[k - 1][0]))], [true, true], JSON.stringify(due));
    await click('Reminders', () => button('Pop-ups and reminders'));
    const link = await until('the button', () => all('a.button.primary').find(a => /Remind/.test(a.innerText)));
    same([link.innerText, link.getAttribute('href')], ['Remind me at 18:00', 'intent://remind?on=1&at=18%3A00#Intent;scheme=scriptorium;package=org.languagescriptorium.app;end']);
    $('#r-at').value = '19:30';
    $('#r-at').dispatchEvent(new Event('input'));
    same([link.innerText, /at=19%3A30#/.test(link.getAttribute('href'))], ['Remind me at 19:30', true]);
    android.postMessage(JSON.stringify({ reminders: { on: true, at: '19:30', allowed: false } }));
    await until('that Android does not let it', () => /Android doesn’t let the app show notifications/.test(said()));
    await until('the numbers for the new time', () => said_.length === 2);
    android.postMessage(JSON.stringify({ reminders: { on: true, at: '19:30', allowed: true } }));
    await until('that it is on', () => /every day at 19:30/.test(said()) && button_('Change it to 19:30').hidden && button_('Turn it off'));
    await pause(200);
    same(said_.length, 2, 'the same numbers again:');
    [said_.length, androids] = [0, { android, said: said_ }];
  },

  async 'and bring up cards, which are answered there'() {
    const { android, said: heard } = androids, reminders = { on: true, at: '19:30', allowed: true };
    all('.choice button').find(b => b.innerText === '1 hour').click();
    all('.choice button').find(b => b.innerText === '3').click();
    same(button_('Turn it on').getAttribute('href'), 'intent://popups?on=1&every=60&cards=3&from=09%3A00&to=21%3A00&lock=1#Intent;scheme=scriptorium;package=org.languagescriptorium.app;end');
    const popups = { on: true, every: 60, cards: 3, from: '09:00', to: '21:00', lock: true, allowed: true };
    android.postMessage(JSON.stringify({ reminders, popups, answers: [] }));
    await until('that they are on', () => /about every hour, between 09:00 and 21:00/.test(said()) && button_('Change it').hidden);
    const its = await until('the cards', () => heard.find(x => x.cards)), cards = its.cards.split('\x1e').map(c => c.split('\x1f'));
    same([cards.length > 0, cards.every(c => c.length === 9 && c[2] && c[3]), its.knows, its.retry], [true, true, 0, 15], its.cards);
    const [id, , front] = cards[0], at = Math.floor(Date.now() / 1000) - 600;
    heard.length = 0;
    android.postMessage(JSON.stringify({ reminders, popups, answers: [[1, id, 7, at]] }));
    await until('that it is taken', () => heard.some(x => x.took === 1));
    await until('the others', () => heard.find(x => x.cards !== undefined && x.knows === 1));
    same(heard.find(x => x.knows === 1).cards.split('\x1e').some(c => c.startsWith(id) && +c.split('\x1f')[1] < Date.now() / 1000), false, 'it is still due:');
    heard.length = 0;
    android.postMessage(JSON.stringify({ reminders, popups, answers: [[1, id, 7, at]] }));          // (it hadn't heard that)
    await until('that it is taken again', () => heard.some(x => x.took === 1));
    await click('Train', () => $('[data-tab=train]'));
    await click('all of them', () => button('All cards'));
    await click('that card', () => all('.list button, li button').find(b => b.innerText.includes(front.split('\n')[0])));
    await until('one answer more, once', () => /7/.test(said()) && (said().match(/Good/g) ?? []).length >= 1);
    const now = { reminders, popups: { ...popups, on: false }, answers: [] };
    heard.length = 0;
    android.postMessage(JSON.stringify({ ...now, shared: ' «μῆνιν», ' }));
    await until('that word, looked up', () => $('input[type=search]')?.value === 'μῆνιν' && $('[data-lang=grc]').getAttribute('aria-pressed') === 'true' && /μῆνις/.test($('.list .word')?.innerText));
    same(heard.some(x => x.got), true);
    android.postMessage(JSON.stringify({ ...now, shared: 'μῆνιν ἄειδε θεὰ\nΠηληϊάδεω Ἀχιλῆος' }));
    await until('a text of somebody’s own', () => $('#o-text')?.value.startsWith('μῆνιν ἄειδε') && /2 lines|paragraph/.test(said()));
  },

  async 'the letters, and a quiz on them'() {
    await click('Train', () => $('[data-tab=train]'));
    await click('Letters', () => button('Letters'));
    await click('zeta', () => all('.tiles button').find(b => b.innerText === 'Ζ ζ'));
    await until('how it was said', () => /The sd in wisdom\./.test(said()) && /In many classes: the dz in adze/.test(said()));
    await click('the quiz', () => button('Quiz me'));
    const learnt = {}, plain = b => b.innerText.replace(/^[✓✗] /, '');
    for (let k = 0; !/You know them all|Done/.test($('.r-over h1')?.innerText ?? ''); k++) {
      if (k > 60) throw new Error('it never ends');
      const which = await until('a question', () => $('.r-front')?.innerText && all('.choices button').length > 1 && $('.r-front').innerText);
      (all('.choices button').find(b => plain(b) === learnt[which]) ?? $('.choices button')).click();
      learnt[which] = plain(await until('what is right', () => $('.choices .right')));
      await click('the next', () => button('Next'));
      await until('it goes on', () => $('.r-over') || $('.r-front').innerText !== which || !$('.choices .right'));
    }
    await until('how it went', () => /Done|You know them all/.test(said()));
    await click('close', () => button('Close'));
    await until('the letters again', () => $('.tiles'));
  },

  async 'a text is downloaded, and read'() {
    await click('Read', () => $('[data-tab=read]'));
    await click('the Library', () => button('Choose a text'));
    await until('its list, which comes by itself', () => /Reading sets/.test(said()) && /The war at Troy/.test(said()));
    await find('iliad');
    await click('the Iliad', () => $('.list .word')?.innerText === 'Iliad' && $('.list button'));
    await until('what there is to say of it', () => /Homer Ὅμηρος/.test(said()) && $('h1').innerText === 'Iliad');
    await click('download it', () => button('Download, '));
    await click('read it', () => $('.actions button.primary')?.innerText === 'Read' && $('.actions button.primary'));
    await until('its first page', () => $('.r-title').innerText.startsWith('Iliad 1.1–45') && all('.w').length > 200);
    same([all('.r-l')[0].dataset.n, all('.r-l')[1].dataset.n, all('.r-l')[4].dataset.n], ['1', undefined, '5']);
    same(all('.r-l')[0].innerText, 'μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος');
    same(fonts(), ['Gentium 400 italic loaded', 'Gentium 400 normal loaded', 'Gentium 700 normal loaded']);
    const { CanvasRenderingContext2D: { prototype: canvas } } = frame.contentWindow, { measureText } = canvas;
    const size = came => { frame.contentDocument.fonts.dispatchEvent(new Event(came)); return parseFloat($('.reader').style.getPropertyValue('--read')); };
    const its = size('loadingdone');
    canvas.measureText = function (text) { return { width: 1.02 * measureText.call(this, text).width }; };       // (as in a wider font)
    same(Math.abs(size('loadingdone') - its / 1.02) < 0.02, true, 'the letters are measured again when their font comes');
    canvas.measureText = measureText;
    same(size('loadingdone'), its);
    await click('the first word', () => $('.w'));
    await until('what it is', () => /from μῆνις · noun · accusative feminine singular\s+wrath, revengeful temper/.test($('.sheet').innerText));
    await click('a card', () => button('Add a card'));
    await until('it is added', () => /On a card: ἡ μῆνις/.test($('.sheet').innerText));
    same($('.w').classList.contains('L1'), true);
    await click('the dictionary', () => button('Dictionary'));
    await until('the entry', () => $('.sheet .entry .h'));
    await click('another word', () => button('Not right?'));
    await until('that there is none', () => /It can’t be a form of any other/.test($('.r-more').innerText));
  },

  async 'the words of a text one by one, without a finger'() {
    const active = () => frame.contentDocument.activeElement, heard = () => $('#heard').textContent;
    await click('the first word', () => $('.page .heard'));
    await until('it, read out', () => $('.w.on') === $('.w') && active().matches('.r-form') && heard().startsWith($('.w').textContent));
    for (const k of [1, 2]) {
      await click('the next', () => $('[aria-label="The next word"]'));
      await until('it, with the arrow still in focus', () => all('.w').indexOf($('.w.on')) === k && active().getAttribute('aria-label') === 'The next word' && heard().startsWith(all('.w')[k].textContent));
    }
    await click('close', () => $('.sheet [aria-label=Close]'));
    await until('on from its line', () => $('.sheet').hidden && active().tagName === 'P');
    const line = all('.page p').filter(p => p.querySelector('.w'))[1];
    line.click();                                      // (a screen reader presses the whole line)
    await until('its first word', () => $('.w.on') === line.querySelector('.w') && !$('.sheet').hidden);
  },

  async 'the way back closes the word first'() {
    const its = frame.contentWindow.history;
    its.back();
    await until('no sheet', () => $('.sheet').hidden && $('.reader'));
    all('.w')[3].click();
    await until('another word', () => /Πηληϊάδεω/.test($('.sheet').innerText));
    $('.sheet [aria-label=Close]').click();
    await until('no sheet again', () => $('.sheet').hidden);
    await pause(200);
    same(!!$('.reader'), true, 'it left the text');
    $('.r-title').click();
    await click('book 2', () => $('.books button:last-child'));
    await click('its page', () => /^2\.1–3/.test($('.pages').innerText) && $('.pages button'));
    await until('book 2', () => /Iliad 2\.1–3/.test($('.r-title').innerText));
    $('.r-title').click();
    await until('the field', () => $('.sheet input[type=search]'));
    for (const [typed, where] of [['1.50', /Iliad 1\.46–60/], ['2.1', /Iliad 2\.1–3/]]) {
      if (!$('.sheet input')) { $('.r-title').click(); await until('the field again', () => $('.sheet input[type=search]')); }
      $('.sheet input').value = typed;
      $('.sheet input').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
      await until(typed, () => where.test($('.r-title').innerText) && $('.sheet').hidden);
      await pause(200);
      $('.r-title').click();
      await until('the field once more', () => !$('.sheet').hidden && $('.sheet input[type=search]'));
    }
    $('.sheet [aria-label=Close]').click();
    await pause(200);
    its.back();
    await until('the text', () => $('h1')?.innerText === 'Iliad' && button('Words to learn'));
  },

  async 'words are marked, and saved as a quote'() {
    await click('read on', () => $('.actions button.primary'));
    await until('where it was', () => /Iliad 2\.1–3/.test($('.r-title').innerText));
    const choose = async (a, b) => {
      const s = frame.contentWindow.getSelection(), r = frame.contentDocument.createRange(), its = all('.w');
      r.setStart(its[a].firstChild, 1);
      r.setEnd(its[b].firstChild, 1);
      s.removeAllRanges();
      s.addRange(r);
      await until('what to do with it', () => button('Save as a quote'));
    };
    await choose(1, 6);
    $('.sheet [data-color=blue]').click();
    await until('it is blue', () => all('.w[data-color=blue]').length === 6);
    await choose(0, 2);
    button('Save as a quote').click();
    await until('it is saved', () => /Saved: Homer, Iliad 2\.1/.test($('.said')?.innerText));
    all('.w')[5].click();
    await click('a note', () => button('Write a note'));
    (await until('the field', () => $('.sheet textarea'))).value = 'the son of Peleus';
    button('Save').click();
    await until('it has a note', () => all('.w[data-note]').length === 6);
    await click('leave', () => $('[aria-label="Close the text"]'));
    await click('back to the Library', () => $('h1')?.innerText === 'Iliad' && $('[aria-label=Back]'));
    await until('what was typed there', () => $('input')?.value === 'iliad' && $('.list .good'));
    $('[aria-label=Back]').click();
    await click('what is saved', () => button('Quotes and marks'));
    await until('both', () => all('.quote').length === 2 && /the son of Peleus/.test(said()));
  },

  async 'the lines scan, and the words have other colours'() {
    await click('open it', () => button('Open'));
    await until('the text', () => $('.on'));
    await click('how it looks', () => $('[aria-label="How the page looks"]'));
    await click('by case', () => button('Case'));
    await until('it is so', () => $('.reader').dataset.by === '2');
    await click('scansion', () => $('.sheet input[type=checkbox]'));
    await until('the feet', () => all('.r-l')[0].querySelectorAll('[data-q]').length === 16);
    same([...all('.r-l')[0].querySelectorAll('[data-q]')].map(x => x.dataset.q[0]).join(''), 'lsslsslllsslssle');
    $('.sheet input[type=checkbox]').click();
    await until('no feet', () => !$('.ft'));
    await click('leave', () => $('.sheet [aria-label=Close]'));
  },

  async 'the words of a text are learnt'() {
    await click('Read', () => $('[data-tab=read]'));
    await click('about the Iliad', () => $('[aria-label="About Iliad"]'));
    await click('its words', () => button('Words to learn'));
    await until('the most common', () => all('.tick').length > 5 && /You have cards for \d+ % of its words/.test(said()));
    all('.tick input').forEach((x, i) => { if (i && x.checked) x.click(); });
    await click('add one', () => button('Add 1 card'));
    await until('it is there', () => /1 new card in Pre-read › Iliad/.test($('#status').innerText));
    $('[aria-label=Back]').click();
    await click('search in it', () => button('Search in it'));
    await until('the field', () => $('.part input'));
    $('.part input').value = 'menis';
    $('.part input').dispatchEvent(new Event('input'));
    $('form').requestSubmit();
    await until('every place', () => /μῆνις: 10 times, in 1 text/.test(said()));
    same(all('.list b').slice(0, 2).map(b => b.innerText), ['μῆνιν', 'μῆνιν']);
    await click('all of them', () => button('All 10'));
    await until('all of them', () => all('.list button').length === 10);
    all('.list button')[9].click();
    await until('it, in the text', () => /Iliad 2\.1–3/.test($('.r-title').innerText) && $('.on')?.innerText === 'μῆνιν');
    $('.sheet [aria-label=Close]').click();
    await pause(200);
  },

  async 'a text of my own is read by the phone'() {
    await click('leave', () => $('[aria-label="Close the text"]'));
    await until('the search again', () => $('.part'));
    $('[data-tab=today]').click();
    $('[data-tab=read]').click();
    await click('add one', () => button('Add your own'));
    (await until('the field', () => $('#o-text'))).value = 'μῆνιν ἄειδε θεά.\n\nλόγου ἀνδρῶν.';
    $('#o-text').dispatchEvent(new Event('input'));
    await until('what comes of it', () => /2 paragraphs, numbered from 1/.test(said()));
    $('#o-title').value = 'Two lines';
    await click('read it in', () => button('Read it in'));
    await click('read it', () => $('h1')?.innerText === 'Two lines' && $('.actions button.primary')?.innerText === 'Read' && $('.actions button.primary'));
    await until('its page', () => $('.w')?.innerText === 'μῆνιν' && all('.w').length === 5);
    all('.w')[3].click();
    await until('a word of it', () => /from λόγος/.test($('.sheet').innerText));
    $('.sheet [aria-label=Close]').click();
    await pause(200);
    await click('leave', () => $('[aria-label="Close the text"]'));
    await click('delete it', () => button('Delete it for good'));
    await click('really', () => button('Really delete?'));
    await click('Read', () => $('h1')?.innerText !== 'Two lines' && $('[data-tab=read]'));
    await until('it is gone', () => $('[aria-label="About Iliad"]') && !/Two lines/.test(said()));
    await click('the Iliad again', () => $('.mine .places'));
    await click('and out of it', () => $('.w') && $('[aria-label="Close the text"]'));
    await until('the texts', () => $('.mine'));
  },

  async 'whole sentences are read, and a card asks with one'() {
    await click('add a text', () => button('Add your own'));
    (await until('the field', () => $('#o-text'))).value = 'ἵππος λόγου ἀνδρῶν μῆνιν. λόγου ἵππος ἀνδρῶν.';
    $('#o-text').dispatchEvent(new Event('input'));
    await until('what comes of it', () => /1 paragraph/.test(said()));
    $('#o-title').value = 'Of a horse';
    await click('read it in', () => button('Read it in'));
    await until('it is there', () => $('h1')?.innerText === 'Of a horse' && $('.actions button.primary')?.innerText === 'Read');
    await click('Train', () => $('[data-tab=train]'));
    await click('Sentences', () => button('Sentences'));
    await until('what there is', () => /Three · 1/.test(said()) && /Two · 1/.test(said()));
    await click('three new words', () => button('Three · 1'));
    await until('it is so', () => button('Three · 1').getAttribute('aria-pressed') === 'true');
    await click('begin', () => button('Begin'));
    await until('a sentence', () => $('.sentence')?.innerText === 'ἵππος λόγου ἀνδρῶν μῆνιν.');
    await click('a word', () => all('.w')[2]);
    await until('what it is', () => /from ἀνήρ/.test($('.sheet').innerText));
    await click('close it', () => $('.sheet [aria-label=Close]'));
    await pause(200);
    const mine = $('.r-card textarea');
    mine.value = 'A horse of speech';
    mine.dispatchEvent(new Event('input'));
    await click('in English', () => button('In English'));
    await until('word by word', () => /None of the translations/.test(said()) && all('.each dt').length === 4 && /from λόγος · noun/.test(said()));
    await click('the next', () => button('Next'));
    await until('there is no other', () => /You’ve translated every one of these/.test(said()));
    await click('choose', () => button('Choose others'));
    await click('what I made of it', () => button('Your translations · 1'));
    await until('it is kept', () => /A horse of speech/.test(said()) && $('.quote'));
    $('[aria-label=Back]').click();
    await click('Train', () => $('select') && $('[data-tab=train]'));
    await click('all cards', () => button('All cards'));
    await find('μῆνις');
    await click('the card', () => all('.list .places').every(x => /μῆνις/.test(x.innerText)) && $('.list .places'));
    await click('in a sentence', () => /with the word missing/.test(said()) && $('.tick input'));
    await until('such as', () => /such as: ἵππος λόγου ἀνδρῶν μῆνιν\./.test(said()));
    $('.tick input').click();
    await until('as it was', () => !/such as/.test(said()) && !$('.tick input').checked);
    await click('Read', () => $('[data-tab=read]'));
    await click('about it', () => $('[aria-label="About Of a horse"]'));
    await click('delete it', () => button('Delete it for good'));
    await click('really', () => button('Really delete?'));
    await until('it is gone', () => $('h1')?.innerText !== 'Of a horse');
  },

  async 'greek and latin together'() {
    await click('Train', () => $('[data-tab=train]'));
    await click('the two together', () => button('Greek and Latin'));
    await click('pairs', () => button('Match pairs'));
    await click('download the words of both', () => button('Download Greek and Latin'));
    await until('seven pairs', () => all('.tile').length === 14, 40);
    const [left, right] = [0, 1].map(k => () => [...all('.board > div')[k].children]);
    for (let tries = 0; $('.board'); tries++) {
      if (tries > 60) throw new Error('it never ends');
      const a = left().find(b => !b.disabled), free = right().filter(b => !b.disabled), before = $('main [role=status]').innerText;
      a.click();
      // (when the words have only just come the page may be drawn once more, and nothing is chosen then)
      await until('it is chosen', () => left().some(b => b.getAttribute('aria-pressed') === 'true') || void left().find(b => !b.disabled)?.click());
      right().filter(b => !b.disabled)[tries % free.length].click();
      await until('what it is', () => !$('.board') || $('main [role=status]').innerText !== before);
      await until('it goes on', () => !$('.tile.not'));
    }
    same(all('.pairs li').length, 7);
    $('[aria-label=Back]').click();
    await click('texts', () => button('Texts side by side'));
    await click('the Bible', () => button('Open'));
    await until('John', () => /^ΕΝ ΑΡΧΗ ἦν ὁ λόγος/.test($('.verse [lang=grc]')?.innerText));
    all('.verse .w')[4].click();
    await until('its partner', () => all('.verse .on').map(w => w.innerText).join() === 'λόγος,Verbum' && /^λόγος .* and verbum/.test($('[role=status].stuck').innerText));
    await click('Train', () => $('[data-tab=train]'));
  },

  async 'a model reads the words of a text in their sentence'() {
    await click('More', () => $('[data-tab=more]'));
    await click('Dictionaries', () => button('Dictionaries'));
    await click('OdyCy', () => $('[data-pack=odycy] button.primary'));
    await until('it is there', () => /On your phone/.test($('[data-pack=odycy]').innerText));
    await click('Read', () => $('[data-tab=read]'));
    await click('add a text', () => button('Add your own'));
    (await until('the field', () => $('#o-text'))).value = 'τοῦ λόγου ἵππος ἔχει.';
    $('#o-text').dispatchEvent(new Event('input'));
    await until('what comes of it', () => /1 paragraph/.test(said()));
    $('#o-title').value = 'With a model';
    await click('read it in', () => button('Read it in'));
    await click('read it', () => $('h1')?.innerText === 'With a model' && $('.actions button.primary')?.innerText === 'Read' && $('.actions button.primary'));
    await until('its words', () => all('.w').length === 4);
    all('.w')[0].click();
    await until('its headword', () => /from ὁ/.test($('.sheet').innerText));      // (as the model's own table has it)
    $('.sheet [aria-label=Close]').click();
    await pause(200);
    await click('leave', () => $('[aria-label="Close the text"]'));
    await click('delete it', () => button('Delete it for good'));
    await click('really', () => button('Really delete?'));
    await click('Read', () => $('h1')?.innerText !== 'With a model' && $('[data-tab=read]'));
    await click('the Iliad again', () => $('[aria-label="About Iliad"]') && !/With a model/.test(said()) && $('.mine .places'));
    await click('and out of it', () => $('.w') && $('[aria-label="Close the text"]'));
    await until('the texts', () => $('.mine'));
    await click('More', () => $('[data-tab=more]'));
    await click('Dictionaries', () => button('Dictionaries'));
    await click('delete it', () => $('[data-pack=odycy] button[aria-label^=Delete]'));
    await click('really', () => button('Really delete?'));
    await until('it is gone', () => /Download/.test($('[data-pack=odycy]').innerText));
  },

  async 'something is written, and compared'() {
    await click('Train', () => $('[data-tab=train]'));
    await click('Writing', () => button('Writing'));
    await click('begin', () => button('Begin'));
    const box = await until('the first one', () => /ὁ παῖς τρέχει/.test(said()) && $('.r-card textarea'));
    box.value = 'οἱ παῖδες τρέχουσι';
    box.dispatchEvent(new Event('input'));
    await click('compare', () => button('Compare'));
    await until('that it is right', () => /That’s it/.test(said()));
    await click('the next', () => button('Next'));
    await click('show me', () => /ξένος καλός/.test(said()) && button('Show me'));
    await until('the answer', () => /οἱ ξένοι καλοί εἰσιν/.test(said()));
    await click('stop', () => $('[aria-label=Stop]'));
    await until('how far', () => /2 of \d+ done/.test(said()));
    await click('Train', () => $('[data-tab=train]'));
  },

  async 'the first weeks'() {
    await click('Train', () => $('[data-tab=train]'));
    await click('First weeks', () => button('First weeks'));
    await until('the steps', () => all('.step').length === 5 && $('.step[open] summary').innerText.includes('words'));      // (the letters were done above)
    same($('.step .good')?.innerText, '✓');
    await click('I know these', () => all('.step[open] button').find(b => b.innerText === 'I know these'));
    await until('the next one', () => $('.step[open] summary').innerText.includes('The first forms') && all('.step[open] td').length > 30);
    await click('Train', () => $('[data-tab=train]'));
  },

  async 'a form is named, and shown'() {
    await click('Train', () => $('[data-tab=train]'));
    await click('Forms', () => button('Forms'));
    await click('Name the form', () => all('.picks button').find(b => b.innerText === 'Name the form'));
    await click('begin', () => button('Begin'));
    await until('a question, or that there is none', () => $('.r-front') || /There are none/.test(said()));
    if ($('.r-front')) { await click('show me', () => button('Show me')); await until('what it is', () => $('.told h2')); }
    await click('stop', () => $('[aria-label=Stop]'));
    await until('the choice again', () => /Which forms/.test(said()));
    await click('Read', () => $('[data-tab=read]'));
    await until('the texts', () => $('.mine'));
  },

  async 'by its meaning in English, and in a language that is not there'() {
    await click('Today', () => $('[data-tab=today]'));
    await click('the search', () => $('.opens'));
    await click('English', () => $('[data-lang=en]'));
    await type('horse');
    await until('the horses', () => all('.list .word').map(w => w.innerText).join() === 'ἵππος,κόττος');
    await click('Latin', () => $('[data-lang=la]'));
    await until('what to do', () => /no Latin dictionary/.test(said()));
  },

  async 'one is deleted, and another comes'() {
    await click('the choice', () => button('Choose dictionaries'));
    await click('delete', () => $('[data-pack=greek-forms] button[aria-label^=Delete]'));
    await click('really', () => button('Really delete?'));
    await until('it is gone', () => /Download/.test($('[data-pack=greek-forms]').innerText));
    await click('Lewis & Short', () => $('[data-pack=ls] button'));
    await until('it has come', () => /On your phone/.test($('[data-pack=ls]').innerText));
  },

  async 'it starts again without the internet, with all that was there'() {
    await fetch('/off', { method: 'POST', body: '' });
    await open();
    await click('Today', () => $('[data-tab=today]'));
    await click('the search', () => $('.opens'));
    await click('Latin', () => $('[data-lang=la]'));
    await type('rex');
    await until('the king', () => /a ruler, a king/.test(said()));
    await click('Greek', () => $('[data-lang=grc]'));
    await type('logos');
    await until('the word', () => $('.list .word')?.innerText === 'λόγος');
    await click('Today', () => $('[data-tab=today]'));
    await click('go on reading', () => all('.card button.primary').find(b => b.innerText === 'Read'));
    await until('the page', () => /Iliad 2\.1–3/.test($('.r-title').innerText) && all('.w[data-color=blue]').length === 6);
    same(fonts().filter(f => !f.endsWith(' loaded')), [], 'the font is on the phone');
    await click('leave', () => $('[aria-label="Close the text"]'));
  },

  async 'a reminder opens it where it is about'() {
    const came = new Promise(done => frame.addEventListener('load', done, { once: true }));
    frame.src = '/app/?go=find';
    await came;
    await until('the search', () => $('input[type=search]'), 60);
    same(frame.contentWindow.location.search, '');
  },

  async 'every page has a heading, and everything on it a name'() {
    const { history, dispatchEvent, PopStateEvent, getComputedStyle } = frame.contentWindow;
    const named = x => (x.getAttribute('aria-label') || x.innerText || x.labels?.[0]?.innerText || x.alt || '').trim();
    for (const at of ['find', 'today', 'train', 'read', 'notes', 'more', 'deck', 'stats', 'rules', 'library', 'search', 'saved', 'own', 'weeks', 'letters', 'forms', 'sentences', 'scansion', 'writing', 'both', 'bible', 'pairs', 'beside', 'alike', 'packs', 'looks',
      'about', 'together', 'copies', 'notetrash', 'card']) {
      history.pushState({ at, tab: 'more', deep: 1 }, '');
      dispatchEvent.call(frame.contentWindow, new PopStateEvent('popstate'));
      await pause(350);
      same(all('main h1').length, 1, `${at}: headings`);
      const bare = all('main button, main a[href], main input, main select, main textarea, main summary, main [role=button], nav button').filter(x => x.checkVisibility() && !named(x)).map(x => x.outerHTML.slice(0, 200));
      same(bare, [], at);
      same(all('main img:not([alt])').length, 0, `${at}: pictures`);
    }
    await click('Today', () => $('[data-tab=today]'));
  },

  async 'the colours can be chosen'() {
    await click('More', () => $('[data-tab=more]'));
    await click('Appearance', () => button('Appearance'));
    await click('Light', () => button('Light'));
    same(frame.contentWindow.getComputedStyle(frame.contentDocument.body).backgroundColor, 'rgb(250, 249, 246)');
    await click('Dark', () => button('Dark'));
    same(frame.contentWindow.getComputedStyle(frame.contentDocument.body).backgroundColor, 'rgb(28, 29, 34)');
  },
};
