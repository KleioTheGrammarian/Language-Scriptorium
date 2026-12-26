// A stand-in for a browser's directory, whose power can be cut: what was written since the last flush is then there, or not, or half.
export class Disk {
  constructor(chance = Math.random) { this.files = new Map(); this.chance = chance; this.room = Infinity; }

  async * keys() { yield* [...this.files.keys()]; }

  async getFileHandle(name, { create } = {}) {
    if (!this.files.has(name)) {
      if (!create) throw Object.assign(new Error(name), { name: 'NotFoundError' });
      const empty = new Uint8Array(0);
      this.files.set(name, { safe: empty, now: empty, since: [], taken: false });
    }
    return { createSyncAccessHandle: async () => this._handle(name) };
  }

  async removeEntry(name) { if (this.files.get(name).taken) throw new Error(`${name} is open`); this.files.delete(name); }

  _handle(name) {
    const f = this.files.get(name), disk = this;
    if (f.taken) throw Object.assign(new Error(name), { name: 'NoModificationAllowedError' });
    f.taken = true;
    const change = its => {
      if (!f.taken) throw new Error(`${name} is closed`);
      if (f.now === f.safe) f.now = f.safe.slice();                 // (what was flushed stays as it is)
      f.now = changed(f.now, its);
      f.since.push(its);
    };
    const flush = () => { f.safe = f.now; f.since = []; };
    return {
      getSize: () => f.now.length,
      read(to, { at }) { const part = f.now.subarray(at, at + to.length); to.set(part); return part.length; },
      write(from, { at }) {
        const all = [...disk.files.values()].reduce((n, x) => n + x.now.length, 0), more = Math.max(0, at + from.length - f.now.length);
        if (all + more > disk.room) throw Object.assign(new Error('full'), { name: 'QuotaExceededError' });
        change({ at, bytes: from.slice() });
        return from.length;
      },
      truncate(size) { change({ size }); },
      flush,
      close() { flush(); f.taken = false; },
    };
  }

  /** The disk as it could be found when the power is cut now. */
  cut() {
    const after = new Disk(this.chance);
    for (const [name, f] of this.files) {
      let its = f.safe.slice();
      for (const x of f.since) {
        const luck = this.chance();
        if (luck < 0.4) its = changed(its, x);
        else if (luck < 0.7 && x.bytes) its = changed(its, { at: x.at, bytes: x.bytes.subarray(0, Math.floor(this.chance() * x.bytes.length)) });
      }
      after.files.set(name, { safe: its, now: its, since: [], taken: false });
    }
    return after;
  }
}

/** What a file is after a change. It's changed where it is, if that needs no more room. */
function changed(had, { size, at, bytes }) {
  if (bytes && at + bytes.length <= had.length) { had.set(bytes, at); return had; }
  const b = new Uint8Array(size ?? at + bytes.length);
  b.set(had.subarray(0, b.length));
  if (bytes) b.set(bytes, at);
  return b;
}
