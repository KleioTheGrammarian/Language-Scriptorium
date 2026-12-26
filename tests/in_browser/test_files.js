// Tests of the phone's storage (phone/files.js).
import { Files, sum } from '../../phone/files.js';
import { Disk } from './disk.js';

const ROUNDS = 60;                                     // each time, the power is cut three times in a row
const text = s => new TextEncoder().encode(s), said = b => new TextDecoder().decode(b);

function same(a, b, why = '') {
  const [x, y] = [a, b].map(v => JSON.stringify(v) ?? 'nothing');
  if (x !== y) throw new Error(`${why}\n  ${x.slice(0, 600)}\nisn't\n  ${y.slice(0, 600)}`);
}

function fails(code, fn) {
  try { fn(); } catch (e) { same(e.code, code); return; }
  throw new Error(`it should have failed: ${code}`);
}

/** The same numbers each time, so that a test that fails can be looked into (mulberry32). */
function dice(seed) {
  return () => {
    seed = seed + 0x6D2B79F5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}

const whole = (files, f) => { const b = new Uint8Array(f.size); files.read(f, b, 0); return b; };
const marked = (files, f) => `${f.size}:${sum(whole(files, f))}`;

/** Every path, with what's in it. */
function all(files) {
  return Object.fromEntries([...files.all()].map(f => [files.path(f), f.folder ? 'folder' : marked(files, f)]).sort((a, b) => a[0] < b[0] ? -1 : 1));
}

/** Write a file as a program does. */
function put(files, path, what) {
  const names = path.split('/'), name = names.pop(), f = files.find(path) ?? files.make(files.find(names.join('/')), name);
  files.use(f);
  files.resize(f, 0);
  files.write(f, typeof what === 'string' ? text(what) : what, 0);
  files.leave(f);
  return f;
}

async function again(files, disk) { files.close(); return Files.open(disk); }

export const tests = {
  async 'what is written is there the next time'() {
    const disk = new Disk();
    let files = await Files.open(disk);
    files.makeFolder(files.root, 'notes');
    put(files, 'notes/Ὅμηρος.md', 'μῆνιν ἄειδε'); put(files, 'cards.db', 'SQLite'); put(files, 'large.zip', new Uint8Array(400000).fill(7));
    await files.settle();
    files = await again(files, disk);
    same(said(whole(files, files.find('notes/Ὅμηρος.md'))), 'μῆνιν ἄειδε');
    same(said(whole(files, files.find('cards.db'))), 'SQLite');
    same([files.find('large.zip').size, whole(files, files.find('large.zip')).every(x => x === 7)], [400000, true]);
    same(['cards.db', 'large.zip', 'notes/Ὅμηρος.md'].map(n => !!files.find(n).own), [true, true, false], 'files of their own');
    same(files.lost, 0);
  },

  async 'a file takes the place of another, and a folder moves with all that is in it'() {
    const disk = new Disk();
    let files = await Files.open(disk);
    const a = files.makeFolder(files.root, 'a');
    put(files, 'a/x.md', 'one'); put(files, 'a/x.tmp', 'two'); put(files, 'a/old.db', 'old'); put(files, 'a/new.db', 'new!');
    files.move(files.find('a/x.tmp'), a, 'x.md');
    files.move(files.find('a/new.db'), a, 'old.db');
    files.move(a, files.root, 'b');
    const right = { b: 'folder', 'b/old.db': `4:${sum(text('new!'))}`, 'b/x.md': `3:${sum(text('two'))}` };
    same(all(files), right);
    await files.settle();
    files = await again(files, disk);
    same(all(files), right);
    fails('ENOTEMPTY', () => files.remove(files.find('b')));
    fails('EINVAL', () => files.move(files.find('b'), files.find('b'), 'c'));
    fails('EEXIST', () => files.make(files.find('b'), 'x.md'));
  },

  async 'an open file can be read after it is gone, and its place is not used until it is closed'() {
    const files = await Files.open(new Disk()), db = put(files, 'a.db', 'database'), note = put(files, 'a.md', 'a note');
    files.use(db); files.use(note);
    files.remove(db); files.remove(note);
    for (let i = 0; i < 20; i++) put(files, `b${i}.db`, 'something else');
    await files.settle();
    same([said(whole(files, db)), said(whole(files, note))], ['database', 'a note']);
    files.leave(db); files.leave(note);
    same(db.own, undefined);
  },

  async 'more databases than there are files ready'() {
    const disk = new Disk(), names = Array.from({ length: 30 }, (_, i) => `d${i}.db`);
    let files = await Files.open(disk);
    for (const n of names) put(files, n, `this is ${n}`);
    same([...files.all()].filter(f => f.own).length, 8);
    for (let i = 0; i < 4; i++) await files.settle();
    same([...files.all()].filter(f => !f.own).length, 0, 'without a file of their own');
    files = await again(files, disk);
    for (const n of names) same(said(whole(files, files.find(n))), `this is ${n}`);
    for (const n of names) files.remove(files.find(n));
    await files.settle();
    same(disk.files.size < 28, true, 'empty files are given back');
  },

  async 'holes are empty, and what was cut off does not come back'() {
    const files = await Files.open(new Disk());
    for (const name of ['a.md', 'a.db']) {
      const f = put(files, name, 'abcdefgh');
      files.use(f); files.resize(f, 3); files.write(f, text('z'), 6); files.leave(f);
      same([...whole(files, f)], [97, 98, 99, 0, 0, 0, 122], name);
    }
  },

  async 'the index is written anew when most of it is out of date'() {
    const disk = new Disk();
    let files = await Files.open(disk);
    files.makeFolder(files.root, 'n');
    put(files, 'k.db', 'kept');
    for (let round = 0; round < 40; round++) {
      for (let i = 0; i < 4; i++) put(files, `n/${i}.md`, new Uint8Array(30000).fill(round + i));
      await files.settle();
    }
    same(files._end < 2_000_000, true, `the index is ${files._end} bytes`);
    const right = all(files);
    files = await again(files, disk);
    same(all(files), right);
    same(whole(files, files.find('n/3.md'))[0], 42);
  },

  async 'a phone that is full says so, and nothing is lost'() {
    const disk = new Disk();
    let files = await Files.open(disk);
    put(files, 'a.md', 'before'); put(files, 'a.db', 'before');
    await files.settle();
    disk.room = 1000;
    const f = files.make(files.root, 'b.md'), db = files.find('a.db');
    files.use(f);
    files.write(f, new Uint8Array(5000), 0);
    fails('ENOSPC', () => files.leave(f));
    fails('ENOSPC', () => files.write(db, new Uint8Array(5000), 6));
    disk.room = Infinity;
    await files.settle();
    files = await again(files, disk);
    same([said(whole(files, files.find('a.md'))), said(whole(files, files.find('a.db'))), files.find('b.md').size], ['before', 'before', 5000]);
  },

  async 'an index of a newer version is left alone'() {
    const disk = new Disk(), files = await Files.open(disk);
    put(files, 'a.md', 'a');
    await files.settle();
    files.close();
    const f = disk.files.get('index.a'), v = new DataView(f.now.buffer);
    v.setUint32(0, 0x53435232);
    v.setUint32(8, sum(f.now.subarray(0, 8)));
    try { await Files.open(disk); } catch (e) { same(e.message.includes('newer version'), true); return; }
    throw new Error('it was opened');
  },

  async 'what came after a torn end is not read later'() {
    const lots = [0.9, 0.1], disk = new Disk(() => lots.shift() ?? 0.9), files = await Files.open(disk);
    put(files, 'a.md', 'a'); await files.settle();
    disk.files.get('index.a').since = [];
    const [a, b, c] = ['one', 'two', 'six'].map(text), f = files.find('a.md');
    for (const its of [a, b]) { files.write(f, its, 0); files.save(f); }          // the first is lost, and the second isn't
    const found = disk.cut();
    let after = await Files.open(found);
    same(said(whole(after, after.find('a.md'))), 'a');
    after.write(after.find('a.md'), c, 0); after.save(after.find('a.md'));         // (as long as the first, so it ends where the second began)
    await after.settle();
    after = await again(after, found);
    same(said(whole(after, after.find('a.md'))), 'six');
  },

  async 'a database replaced again and again needs no more room'() {
    const disk = new Disk(), files = await Files.open(disk);
    for (let i = 0; i < 60; i++) { put(files, 'a.new.db', `the ${i}th`); files.move(files.find('a.new.db'), files.root, 'a.db'); await files.settle(); }
    same(said(whole(files, files.find('a.db'))), 'the 59th');
    same(disk.files.size < 20, true, `${disk.files.size} files`);
  },

  async 'the power is cut at any moment'() {
    for (let seed = 1; seed <= ROUNDS; seed++) {
      let disk = new Disk(dice(seed));
      for (let life = 0; life < 3; life++) disk = await lived(disk, `round ${seed}, life ${life}`);
    }
  },
};

/** Every path with what's in it, as one line. Of a file of its own, only that it's there: SQLite looks after what's in those. */
const line = files => JSON.stringify(Object.fromEntries([...files.all()].map(f => [files.path(f),
  f.folder ? 'folder' : f.own || /\.db/.test(f.name) ? 'its own' : marked(files, f)]).sort((a, b) => a[0] < b[0] ? -1 : 1)));

/** Do this and that with files, cut the power, and see that they're as they were after one of the changes since the last flush. Gives
 *  back the disk as it was found then. */
async function lived(disk, where) {
  const chance = disk.chance, pick = its => its[Math.floor(chance() * its.length)], files = await Files.open(disk);
  const firm = new Map();                              // databases that were flushed, and what was in them then
  // What the files were like: the paths, and which databases were firm, by their paths.
  const now = () => ({ line: line(files), firm: new Map([...firm].filter(([f]) => files.find(files.path(f)) === f).map(([f, was]) => [f, [files.path(f), was]])) });
  let could = [now()];
  const flushed = () => { could = [now()]; };
  /** Write something somewhere in a file, and do something else before it's closed. */
  const write = (f, then) => {
    const size = Math.floor(chance() * (chance() < 0.05 ? 300000 : 300));
    firm.delete(f);
    for (const x of could) x.firm.delete(f);           // (it may be the old, the new or anything between them now)
    files.use(f);
    files.write(f, new Uint8Array(size).fill(1 + Math.floor(chance() * 250)), Math.floor(chance() * (f.size + 1)));
    could.push(now());
    try { then?.(); could.push(now()); } finally { files.leave(f); }
  };
  for (let i = 0, n = Math.floor(chance() * 60); i < n; i++) {
    const every = [...files.all()], up = pick([files.root, ...every.filter(f => f.folder)]), what = chance();
    const name = pick(['a', 'b', 'c', 'd']) + pick(['.md', '.md', '.db', '.tmp', '']), there = up.folder.get(name);
    try {
      if (what < 0.12) files.makeFolder(up, name + '_');
      else if (what < 0.5) {
        if (there?.folder) continue;
        const f = there ?? files.make(up, name);
        could.push(now());
        write(f);
        if (chance() < 0.4) { files.sync(f); if (f.own) firm.set(f, marked(files, f)); flushed(); }
      } else if (what < 0.6) {
        const f = pick(every);
        if (f) files.remove(f);
      } else if (what < 0.8) {
        const f = pick(every);
        if (f) files.move(f, up, name);
      } else if (what < 0.9) {
        const f = pick(every);
        if (f && !f.folder) write(f, () => files.move(f, up, name));
      } else { await files.settle(); flushed(); }
    } catch (e) { if (!['EEXIST', 'ENOTEMPTY', 'EINVAL'].includes(e.code)) throw e; }
    could.push(now());
  }
  const found = disk.cut(), after = await Files.open(found), its = line(after);
  const right = could.filter(x => x.line === its);
  if (!right.length) throw new Error(`${where}: ${its}\nis none of\n${could.map(x => x.line).join('\n')}`);
  const wrong = right.map(x => [...x.firm.values()].filter(([path, was]) => marked(after, after.find(path)) !== was));
  if (!wrong.some(x => !x.length)) throw new Error(`${where}: databases that had been flushed: ${JSON.stringify(wrong[0])}`);
  await after.settle();
  after.close();
  return found;
}
