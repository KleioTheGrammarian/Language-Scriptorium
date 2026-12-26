// A folder on the phone (phone/folder.js) that the devices are kept in step through: what's there on both sides, wherever it's broken off.
// The browser's own storage has folders just like those that somebody chooses.
import { Folder, choose, chosen } from '../../phone/folder.js';

const FOLDER = 'Scriptorium in step', MINE = 'Phone-0123abcd', THEIRS = 'Desk Ω-89abcdef', text = new TextEncoder();
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join(''), sum = async b => hex(await crypto.subtle.digest('SHA-256', b));
const packed = async b => new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer());
function same(a, b, about = '') { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${about} ${JSON.stringify(a).slice(0, 600)} isn't ${JSON.stringify(b).slice(0, 600)}`); }
async function fails(name, fn) { try { await fn(); } catch (e) { same(e.name, name, e.message); return e; } throw new Error(`no ${name}`); }

const files = new Map(), local = {
  get: (path, only) => files.has(path) ? only || files.get(path) : null,
  put: (path, bytes) => { files.set(path, bytes); },
  list: folder => [...files.keys()].filter(p => p.startsWith(`${folder}/`)).map(p => p.slice(folder.length + 1)),
  remove: path => { for (const p of [...files.keys()]) if (p === path || p.startsWith(`${path}/`)) files.delete(p); },
};
let kept = {}, real, left = Infinity;
const folder = new Folder({ get: () => kept, set: its => { kept = structuredClone(its); } }, local);

/** A folder that stops answering after so many things that are done with it, as when the stick is pulled out or the app is closed. */
const frail = its => new Proxy(its, { get(on, what) {
  const x = Reflect.get(on, what, on);
  if (typeof x !== 'function') return x;
  return (...args) => {
    if (['getDirectoryHandle', 'getFileHandle', 'getFile', 'createWritable', 'write', 'close', 'removeEntry', 'entries'].includes(what) && left-- <= 0) throw new DOMException('gone', 'NotFoundError');
    const got = x.apply(on, args);
    if (what === 'entries') return (async function* each() { for await (const [name, one] of got) yield [name, frail(one)]; }());
    return got instanceof Promise ? got.then(y => y instanceof FileSystemHandle || y instanceof WritableStream ? frail(y) : y) : got;
  };
} });

async function part(who, n) {
  const pieces = {}, out = {};
  for (let k = 0; k < 4; k++) {
    const data = text.encode(`${who}, piece ${k}, as it is since ${n - (n + k) % 3}`), its = await sum(data);
    pieces[`p${k}`] = its;
    out[`pieces/${its}`] = await packed(data);
  }
  const picture = text.encode(`${who}, picture ${n >> 1}`);
  out[`pictures/${await sum(picture)}`] = picture;
  out['index.json'] = text.encode(JSON.stringify({ computer: who, time: n, pieces }));
  const names = [];
  for (const say of [`${who}, a note`, `${who}, another as it is since ${n}`]) {
    names.push(await sum(text.encode(say)));
    out[`notes/${names.at(-1)}`] = await packed(text.encode(say));
  }
  out['notes.list'] = await packed(text.encode(JSON.stringify({ time: n, names })));
  return out;
}
const under = async (path, create = true) => { let at = real; for (const n of path.split('/').filter(Boolean)) at = await at.getDirectoryHandle(n, { create }); return at; };
async function put(path, data) {
  const names = path.split('/'), last = names.pop(), up = await under(names.join('/'));
  if (data === null) { await up.removeEntry(last); return; }
  const to = await (await up.getFileHandle(last, { create: true })).createWritable();
  await to.write(data);
  await to.close();
}
async function there(who) {
  const out = [], walk = async (dir, path) => { for await (const [name, x] of dir.entries()) if (x.kind === 'directory') await walk(x, `${path}${name}/`); else if (!name.endsWith('.crswap')) out.push(path + name); };
  try { await walk(await under(`${FOLDER}/${who}`, false), ''); } catch { /* (nothing yet) */ }
  return out.sort();
}
/** What a list of notes names. */
const notesOf = async its => its ? JSON.parse(await new Response(new Blob([its]).stream().pipeThrough(new DecompressionStream('deflate'))).text()).names.map(x => `notes/${x}`) : [];
const have = who => [...files.keys()].filter(p => p.startsWith(`${FOLDER}/${who}/`)).map(p => p.slice(FOLDER.length + who.length + 2)).sort();
async function theyDid(n) {
  const its = await part(THEIRS, n);
  for (const [k, v] of Object.entries(its)) await put(`${FOLDER}/${THEIRS}/${k}`, v);
  for (const old of await there(THEIRS)) if (!its[old]) await put(`${FOLDER}/${THEIRS}/${old}`, null);
  return Object.keys(its).sort();
}
async function weDid(n) {
  const its = await part(MINE, n);
  local.remove(`${FOLDER}/${MINE}`);
  for (const [k, v] of Object.entries(its)) files.set(`${FOLDER}/${MINE}/${k}`, v);
  return Object.keys(its).sort();
}
async function round() { await folder.look(); await folder.bring(MINE); await folder.give(MINE); }
const bytes = async (who, name) => new Uint8Array(await (await (await (await under(`${FOLDER}/${who}`)).getFileHandle(name)).getFile()).arrayBuffer());
const read = async (who, name) => new TextDecoder().decode(await bytes(who, name));

export const tests = {
  async 'one is chosen, and known again'() {
    const root = await navigator.storage.getDirectory();
    await root.removeEntry('of my own', { recursive: true }).catch(() => {});
    real = await root.getDirectoryHandle('of my own', { create: true });
    same([folder.on, folder.name], [false, '']);
    await choose(real, 'a test');                      // (the app's own test has another one)
    const again = await chosen('a test');
    same(await again.isSameEntry(real), true);
    await folder.use(frail(again));
    same([folder.on, folder.name, folder.may], [true, 'of my own', true]);
    await round();
    same([await there(MINE), have(THEIRS)], [[], []], 'there is nothing yet:');
  },

  async 'both ways, and nothing twice'() {
    const mine = await weDid(0), theirs = await theyDid(0);
    await round();
    same(have(THEIRS), theirs); same(await there(MINE), mine);
    const puts = [], was = local.put;
    local.put = (...x) => { puts.push(x[0]); was(...x); };
    await round();
    same(puts, []);
    local.put = was;
  },

  async 'wherever it is broken off'() {
    let n = 1, times = 0;
    for (let after = 0, whole = false; !whole; after += 1 + (after >> 4), n++) {
      const theirs = await theyDid(n), mine = await weDid(n);
      left = after;
      try { await round(); whole = left > 0; } catch (e) { same(['Refused', 'NotFoundError'].includes(e.name), true, e.stack); times++; }
      left = Infinity;
      if (files.has(`${FOLDER}/${THEIRS}/index.json`)) for (const x of Object.values(JSON.parse(new TextDecoder().decode(files.get(`${FOLDER}/${THEIRS}/index.json`))).pieces)) same(files.has(`${FOLDER}/${THEIRS}/pieces/${x}`), true, `after ${after}`);
      for (const x of await notesOf(files.get(`${FOLDER}/${THEIRS}/notes.list`))) same(files.has(`${FOLDER}/${THEIRS}/${x}`), true, `after ${after}, a note`);
      const got = await there(MINE);
      if (got.includes('notes.list')) for (const x of await notesOf(await bytes(MINE, 'notes.list'))) same(got.includes(x), true, `after ${after}, a note there`);
      for (const x of Object.values(JSON.parse(await read(MINE, 'index.json')).pieces)) same(got.includes(`pieces/${x}`), true, `after ${after}, there`);
      await round();
      same(have(THEIRS), theirs, `after ${after}`); same(await there(MINE), mine, `after ${after}, there`);
    }
    same(times > 12, true, `${times}`);
  },

  async 'a piece that has only half arrived is waited for'() {
    const theirs = await theyDid(80), its = await part(THEIRS, 80), piece = theirs.find(x => x.startsWith('pieces/') && !have(THEIRS).includes(x));
    await put(`${FOLDER}/${THEIRS}/${piece}`, its[piece].slice(0, 20));
    await round();
    same([folder.missed, have(THEIRS).includes(piece)], [true, false]);
    await put(`${FOLDER}/${THEIRS}/${piece}`, its[piece]);
    await round();
    same([folder.missed, have(THEIRS)], [false, theirs]);
  },

  async 'a list of notes that is only half there, and a file among them that is large'() {
    const theirs = await theyDid(80), its = await part(THEIRS, 80), was = files.get(`${FOLDER}/${THEIRS}/notes.list`);
    await put(`${FOLDER}/${THEIRS}/notes.list`, its['notes.list'].slice(0, 20));
    await round();
    same([folder.missed, files.get(`${FOLDER}/${THEIRS}/notes.list`)], [true, was]);
    const large = 'f'.repeat(64);
    await put(`${FOLDER}/${THEIRS}/notes.list`, its['notes.list']);
    await put(`${FOLDER}/${THEIRS}/notes/${large}`, new Uint8Array((20 << 20) + 1));
    await round();
    same([folder.missed, have(THEIRS)], [false, theirs]);
    await put(`${FOLDER}/${THEIRS}/notes/${large}`, null);
  },

  async 'the folder may be the one in it, and other things are left alone'() {
    await put(`${FOLDER}/${MINE}/later.list`, text.encode('x'));
    await put(`${FOLDER}/holiday.txt`, text.encode('y'));
    await folder.use(await under(FOLDER));
    const theirs = await theyDid(81), mine = await weDid(81);
    await round();
    same(have(THEIRS), theirs); same(await there(MINE), [...mine, 'later.list'].sort());
    await (await under(FOLDER)).removeEntry(THEIRS, { recursive: true });
    await round();
    same(have(THEIRS), []);
  },

  async 'when it may not, or is not there'() {
    const no = { name: 'locked', kind: 'directory', queryPermission: async () => 'prompt', requestPermission: async () => 'denied' };
    await folder.use(no);
    same([folder.on, folder.may], [true, false]);
    same((await fails('NotAllowed', round)).message, 'The app has to be allowed to use the folder again.');
    await folder.use(frail(real));
    left = 0;
    await fails('Refused', round);
    left = Infinity;
    await folder.use(null);
    await choose(null, 'a test');
    same([folder.on, await chosen('a test')], [false, undefined]);
    await (await navigator.storage.getDirectory()).removeEntry('of my own', { recursive: true });
  },
};
