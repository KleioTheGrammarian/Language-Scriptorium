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
  },

  async 'by its meaning in English, and in a language that is not there'() {
    await click('the search', () => $('.top .icon:last-child'));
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
