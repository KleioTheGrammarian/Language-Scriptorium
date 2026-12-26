// Dropbox (phone/dropbox.js), against a stand-in for it (dropbox.py): what's there on both sides, wherever it's broken off.
import { Dropbox, signIn } from '../../phone/dropbox.js';

const FOLDER = 'Scriptorium in step', MINE = 'Phone-0123abcd', THEIRS = 'Desk Ω-89abcdef', ITS = { key: 'test', at: { www: '/dropbox/dropbox/www', api: '/dropbox/dropbox/api', content: '/dropbox/dropbox/content' } };
const desk = (does, its = {}) => fetch('/desk/dropbox', { method: 'POST', body: JSON.stringify({ does, ...its }) }).then(r => r.json());
const text = new TextEncoder(), b64 = b => btoa(Array.from(b, x => String.fromCharCode(x)).join(''));
const sum = async b => [...new Uint8Array(await crypto.subtle.digest('SHA-256', b))].map(x => x.toString(16).padStart(2, '0')).join('');
function same(a, b, about = '') { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${about} ${JSON.stringify(a).slice(0, 600)} isn't ${JSON.stringify(b).slice(0, 600)}`); }
async function fails(name, fn) { try { await fn(); } catch (e) { same(e.name, name, e.message); return e; } throw new Error(`no ${name}`); }

/** The phone's folder, in memory. */
const files = new Map(), local = {
  get: (path, only) => files.has(path) ? only || files.get(path) : null,
  put: (path, bytes) => { files.set(path, bytes); },
  list: folder => [...files.keys()].filter(p => p.startsWith(`${folder}/`)).map(p => p.slice(folder.length + 1)),
  remove: path => { for (const p of [...files.keys()]) if (p === path || p.startsWith(`${path}/`)) files.delete(p); },
};
let kept = {};
const store = { get: () => kept, set: its => { kept = JSON.parse(JSON.stringify(its)); } }, dropbox = new Dropbox(ITS, store, local);

/** A device's part after so many changes: { a path in it: what's in it }. Some pieces stay, some go and some come. */
async function part(who, n) {
  const pieces = {}, out = {};
  for (let k = 0; k < 7; k++) {
    const data = text.encode(`${who}, piece ${k}, as it is since ${n - (n + k) % 3}`), its = await sum(data);
    pieces[`p${k}`] = its;
    out[`pieces/${its}`] = data;
  }
  const picture = text.encode(`${who}, picture ${n >> 2}`);
  out[`pictures/${await sum(picture)}`] = picture;
  out['index.json'] = text.encode(JSON.stringify({ computer: who, time: n, pieces }));
  const notes = [text.encode(`${who}, a note`), text.encode(`${who}, a note as it is since ${n >> 1}`), text.encode(`${who}, another as it is since ${n}`)], names = [];
  for (const data of notes) { names.push(await sum(data)); out[`notes/${names.at(-1)}`] = data; }
  out['notes.list'] = text.encode(JSON.stringify({ time: n, names }));
  return out;
}
const under = (start, its) => Object.fromEntries(Object.entries(its).map(([k, v]) => [`${start}/${k}`, v]));
/** Whether all that a list of notes names is there. */
const notesOf = its => its ? JSON.parse(new TextDecoder().decode(its)).names.map(x => `notes/${x}`) : [];
const have = who => [...files.keys()].filter(p => p.startsWith(`${FOLDER}/${who}/`)).map(p => p.slice(FOLDER.length + who.length + 2)).sort();
const there = async who => (await desk('files')).filter(p => p.includes(`/${who}/`)).map(p => p.split(`/${who}/`)[1]).sort();

/** The other device has gone on: this is in Dropbox now. */
async function theyDid(n) {
  const its = await part(THEIRS, n), now = await there(THEIRS), put = Object.fromEntries(Object.entries(under(`/${FOLDER}/${THEIRS}`, its)).map(([k, v]) => [k, b64(v)]));
  for (const old of now) if (!its[old]) put[`/${FOLDER}/${THEIRS}/${old}`] = null;
  await desk('put', { files: put });
  return Object.keys(its).sort();
}
/** And so has the phone. */
async function weDid(n) {
  const its = await part(MINE, n);
  local.remove(`${FOLDER}/${MINE}`);
  for (const [k, v] of Object.entries(under(`${FOLDER}/${MINE}`, its))) files.set(k, v);
  return Object.keys(its).sort();
}
async function round() { await dropbox.look(); await dropbox.bring(MINE); await dropbox.give(MINE); }

export const tests = {
  async 'signing in, with a code that is brought or copied'() {
    same([dropbox.can, dropbox.on, new Dropbox({ key: '' }, store, local).can], [true, false, false]);
    await fails('SignedOut', () => dropbox.look());
    const how = await signIn(ITS), page = await (await fetch(how.address)).text(), code = /<p id=code>([^<]+)/.exec(page)[1];
    await fails('SignedOut', () => dropbox.connect({ ...how, code, verifier: 'x'.repeat(64) }));
    const again = await signIn(ITS), its = /<p id=code>([^<]+)/.exec(await (await fetch(again.address)).text())[1];
    await dropbox.connect({ ...again, code: ` ${its} ` });
    same([dropbox.on, Object.keys(kept)], [true, ['refresh']]);
    const back = await signIn(ITS, `${location.origin}/what.json`), came = new URL((await fetch(back.address)).url).searchParams;
    same(came.get('state'), back.state);
    await dropbox.connect({ ...back, code: came.get('code') });
  },

  async 'both ways, and nothing twice'() {
    const theirs = await theyDid(0), mine = await weDid(0);
    await round();
    same(have(THEIRS), theirs); same(await there(MINE), mine);
    await desk('asked');
    await round();
    same(await desk('asked'), ['files/list_folder/continue'], 'there was nothing to do');
    const now = await theyDid(1);
    await round();
    same(have(THEIRS), now, 'what they no longer use is gone here');
    same((await desk('asked')).filter(x => x === 'files/download').length, 2 + now.filter(x => !theirs.includes(x)).length);
  },

  async 'wherever it is broken off'() {
    let n = 2, times = 0;
    for (const late of [false, true]) {
      for (let after = 0, whole = false; !whole; after++, n++) {
        const theirs = await theyDid(n), mine = await weDid(n), was = JSON.parse(new TextDecoder().decode(files.get(`${FOLDER}/${THEIRS}/index.json`))).time;
        await desk('fail', { what: '', status: 0, after, late, times: 1 });
        try { await round(); whole = true; } catch (e) { same(e.name, 'Offline', e.stack); times++; }
        await desk('mend');
        // what's named is there, on both sides
        const index = JSON.parse(new TextDecoder().decode(files.get(`${FOLDER}/${THEIRS}/index.json`)));
        same([was, n].includes(index.time), true);
        if (index.time === n) for (const x of Object.values(index.pieces)) same(files.has(`${FOLDER}/${THEIRS}/pieces/${x}`), true, `after ${after}`);
        for (const x of notesOf(files.get(`${FOLDER}/${THEIRS}/notes.list`))) same(files.has(`${FOLDER}/${THEIRS}/${x}`), true, `after ${after}, a note`);
        const got = await there(MINE), sent = await dropbox.ask('files/download', { path: `/${FOLDER}/${MINE}/index.json` }, undefined, true);
        for (const x of Object.values(JSON.parse(new TextDecoder().decode(sent)).pieces)) same(got.includes(`pieces/${x}`), true, `after ${after}, there`);
        const list = got.includes('notes.list') && await dropbox.ask('files/download', { path: `/${FOLDER}/${MINE}/notes.list` }, undefined, true);
        for (const x of notesOf(list)) same(got.includes(x), true, `after ${after}, a note there`);
        // and the next time it's all as it should be
        await round();
        same(have(THEIRS), theirs, `after ${after}`); same(await there(MINE), mine, `after ${after}, there`);
      }
    }
    same(times > 12, true, `${times}`);                 // (once for every request there is, with and without its being done)
  },

  async 'what has not all arrived there is waited for'() {
    const theirs = await theyDid(50), piece = theirs.find(x => x.startsWith('pieces/') && !have(THEIRS).includes(x)), its = Object.entries(await part(THEIRS, 50)).find(([k]) => k === piece)[1];
    await desk('put', { files: { [`/${FOLDER}/${THEIRS}/${piece}`]: null } });
    await round();
    same(have(THEIRS), theirs.filter(x => x !== piece));
    await desk('put', { files: { [`/${FOLDER}/${THEIRS}/${piece}`]: b64(its) } });
    await round();
    same(have(THEIRS), theirs);
  },

  async 'changed while it is brought'() {
    await theyDid(51);
    await dropbox.look();
    const theirs = await theyDid(52);
    await dropbox.bring(MINE);
    same(dropbox.missed, true);
    await round();
    same([dropbox.missed, have(THEIRS)], [false, theirs]);
  },

  async 'a device that is gone there goes here, and what is not ours is left alone'() {
    await desk('put', { files: { '/Other/notes.txt': b64(text.encode('mine')), [`/${FOLDER}/${MINE}/later.list`]: b64(text.encode('x')), [`/${FOLDER}/${THEIRS}/later/${'0'.repeat(64)}`]: b64(text.encode('y')) } });
    for (const x of await there(THEIRS)) await desk('put', { files: { [`/${FOLDER}/${THEIRS}/${x}`]: null } });
    await round();
    same(have(THEIRS), []);
    same((await desk('files')).filter(p => /Other|later/.test(p)), ['/Other/notes.txt', `/${FOLDER}/${MINE}/later.list`]);
  },

  async 'notes come although a piece of the cards has not arrived, and a phone without notes gives none'() {
    const theirs = await theyDid(60), piece = theirs.find(x => x.startsWith('pieces/')), its = await part(THEIRS, 60);
    await desk('put', { files: { [`/${FOLDER}/${THEIRS}/${piece}`]: null } });
    await weDid(60);
    for (const x of have(MINE).filter(x => x.startsWith('notes'))) local.remove(`${FOLDER}/${MINE}/${x}`);
    await round();
    same(have(THEIRS), theirs.filter(x => x !== piece));
    same((await there(MINE)).filter(x => !/^(later|notes)/.test(x)), have(MINE));
    await desk('put', { files: { [`/${FOLDER}/${THEIRS}/${piece}`]: b64(its[piece]) } });
    // (an app from before notes were carried kept no sizes of the files: it lists them all once more)
    kept = { ...kept, known: Object.fromEntries(Object.entries(kept.known).map(([k, v]) => [k, v.slice(0, 2)])) };
    await desk('asked');
    await round();
    same((await desk('asked'))[0], 'files/list_folder');
    same(have(THEIRS), theirs);
    for (const x of await there(THEIRS)) await desk('put', { files: { [`/${FOLDER}/${THEIRS}/${x}`]: null } });
  },

  async 'the folder is where the computer made it'() {
    const its = { files: { [`/Mine/${FOLDER}/${THEIRS}/index.json`]: b64(text.encode('{"pieces": {}}')) } };
    for (const p of await desk('files')) its.files[p] = null;
    await desk('put', its);
    await round();
    same([dropbox.root, have(THEIRS)], [`/Mine/${FOLDER}`, ['index.json']]);
    same((await there(MINE)).length, (await part(MINE, 0), have(MINE)).length);
  },

  async 'refused for a while, and for good'() {
    await weDid(60);
    await desk('fail', { what: 'files/list_folder/continue', status: 429, times: 1, headers: { 'Retry-After': '1' } });
    await desk('fail', { what: 'upload_session/start', status: 503, times: 1 });
    await desk('fail', { what: 'finish_batch_v2', status: 401, times: 1, said: 'expired_access_token/' });
    await round();
    same(await there(MINE), have(MINE));
    await weDid(61);
    await desk('fail', { what: 'files/upload', status: 409, times: 1, said: 'path/insufficient_space/..' });
    same((await fails('Full', round)).message, 'Your Dropbox is full.');
    await round();
    same(await there(MINE), have(MINE));
    await desk('forget');
    dropbox.until = 0;
    await fails('SignedOut', round);
    same([dropbox.on, dropbox.lost], [false, true]);
  },

  async 'taking it back'() {
    const how = await signIn(ITS), code = /<p id=code>([^<]+)/.exec(await (await fetch(how.address)).text())[1];
    await dropbox.connect({ ...how, code });
    await desk('asked');
    await dropbox.disconnect();
    same([await desk('asked'), dropbox.on, kept], [['auth/token/revoke'], false, {}]);
  },
};
