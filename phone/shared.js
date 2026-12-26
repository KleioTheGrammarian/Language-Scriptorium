// The folder that keeps your devices in step, wherever it is: Dropbox (dropbox.js), or a folder on the phone (folder.js). Every device
// writes only in its own part of it (scriptorium/core/sync.py), so there's nothing to put together here: the others' parts are brought,
// and the phone's own is sent. A part has two lists, each with the files that it names: index.json for the cards and what's with them, and
// notes.list for your notes and graphs (scriptorium/notebook/in_step.py). A list goes after its files, as they must be there then.
export const FOLDER = 'Scriptorium in step', ABOUT = 'About this folder.txt';
const AT_ONCE = 5, LARGE = 20 << 20;                   // files at once; a file among your notes that's larger, as it's kept there, stays there
const SETS = [{ list: 'index.json', subs: ['pieces', 'pictures'] }, { list: 'notes.list', subs: ['notes'] }];
export const wrong = (name, message) => Object.assign(new Error(message), { name });

/** What each place says of itself:
 * parts()              the parts there are, by their folders' names in small letters: { whose: that name, files: { "pieces/3f…": a file } }
 * fetched(file)        what's in it; a Refused if it's just being changed, or not all there yet
 * unchanged(file, its) whether it's still the same as these bytes
 * size(file)           how many bytes it has
 * send(at, names, read, tell)   put files into a part: their names, and what's in each
 * drop(at, files)      take files out of it */
export class Shared {
  /** kept: what the phone keeps of it, { get(), set(what) }. local: the phone's folder, { get(path, onlyWhether), put(path, bytes),
   * list(folder), remove(path) }. */
  constructor(kept, local) { Object.assign(this, { kept, local, missed: false }); }

  /** Bring what the other devices have written since, and take away here what isn't there any more. Whether there was anything.
   * `missed` says that something was changed there meanwhile, so that it's worth looking again. */
  async bring(mine, tell = () => {}) {
    const parts = this.parts(), todo = [], had = this.kept.get().brought ?? [];
    let came = false, done = 0;
    this.missed = false;
    for (const whose of had) if (!parts[whose.toLowerCase()]) { this.local.remove(`${FOLDER}/${whose}`); came = true; }
    for (const { whose, files: its } of Object.values(parts)) {
      if (whose.toLowerCase() === mine.toLowerCase() || !its['index.json']) continue;
      const here = `${FOLDER}/${whose}`;
      for (const { list, subs } of SETS) {
        if (!its[list]) {
          if (this.local.get(`${here}/${list}`, true)) { for (const x of [list, ...subs]) this.local.remove(`${here}/${x}`); came = true; }
          continue;
        }
        const had = this.local.get(`${here}/${list}`), same = !!had && await this.unchanged(its[list], had);
        try {
          const index = same ? had : await this.fetched(its[list]), all = Object.keys(its).filter(x => subs.some(sub => x.startsWith(`${sub}/`)));
          if (list === 'index.json') {                  // (it says which pieces it needs, and one that's not there yet is waited for)
            let pieces;
            try { pieces = Object.values(JSON.parse(new TextDecoder().decode(index)).pieces).map(x => `pieces/${x}`); } catch { continue; }     // (it isn't one)
            all.splice(0, all.length, ...pieces, ...all.filter(x => !x.startsWith('pieces/')));
          }
          const wants = [];
          for (const x of all) if (its[x] && !this.local.get(`${here}/${x}`, true) && !(subs[0] === 'notes' && await this.size(its[x]) > LARGE)) wants.push(x);
          if (!same || wants.length) todo.push({ here, its, list, index, all, subs, wants });
        } catch (e) { if (e.name !== 'Refused') throw e; this.missed = true; }
      }
    }
    const n = todo.reduce((k, x) => k + x.wants.length, 0);
    for (const { here, its, list, index, all, subs, wants } of todo) {
      const left = [...wants];
      try {
        await Promise.all(Array.from({ length: AT_ONCE }, async () => {
          for (let x; (x = left.pop());) { this.local.put(`${here}/${x}`, await this.fetched(its[x])); tell(++done, n); }
        }));
      } catch (e) { if (e.name !== 'Refused') throw e; this.missed = true; continue; }
      this.local.put(`${here}/${list}`, index);
      for (const sub of subs) for (const x of this.local.list(`${here}/${sub}`)) if (!all.includes(`${sub}/${x}`)) this.local.remove(`${here}/${sub}/${x}`);
      came = true;
    }
    this.kept.set({ ...this.kept.get(), brought: Object.values(parts).map(x => x.whose).filter(x => x.toLowerCase() !== mine.toLowerCase()) });
    return came;
  }

  /** Send what's new of the phone's own part, and take away what it doesn't use any more. Whether there was anything. */
  async give(mine, tell = () => {}) {
    const its = this.parts()[mine.toLowerCase()]?.files ?? {}, read = name => this.local.get(`${FOLDER}/${mine}/${name}`);
    if (!read('index.json')) return false;
    const about = !Object.keys(this.parts()).length && this.local.get(`${FOLDER}/${ABOUT}`);
    if (about) await this.send('', [ABOUT], () => about);
    let gave = false;
    for (const { list, subs } of SETS) {
      const here = subs.flatMap(sub => this.local.list(`${FOLDER}/${mine}/${sub}`).map(name => `${sub}/${name}`)), index = read(list), news = here.filter(x => !its[x]);
      if (!index) continue;
      if (news.length) await this.send(mine, news, read, tell);
      const same = !!its[list] && await this.unchanged(its[list], index), old = Object.keys(its).filter(x => subs.some(sub => x.startsWith(`${sub}/`)) && !here.includes(x));
      if (!same) await this.send(mine, [list], read);
      if (old.length) await this.drop(mine, old.map(x => its[x]));
      gave ||= news.length > 0 || !same;
    }
    return gave;
  }
}
