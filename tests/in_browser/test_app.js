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
    await until('the commonest', () => all('.tick').length > 5 && /You have cards for \d+ % of its words/.test(said()));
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
    await click('leave', () => $('[aria-label="Close the text"]'));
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
