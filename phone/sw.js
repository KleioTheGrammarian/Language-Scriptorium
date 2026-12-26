// Keeps the app on the phone, so that it needs no internet: the pages, the program and Python, each checked against what it must add up
// to. maintenance/build_phone.py writes in here what there is. A new build is fetched beside the one in use, taking over what hasn't
// changed, and is used from the next start on: never half of one and half of the other. The dictionaries aren't kept here: they're
// among the phone's files (worker.js).
const BUILD = /*BUILD*/;
const KEEP = /*KEEP*/;                                 // { name: [what it adds up to, bytes] }
const OURS = 'scriptorium-app-', NAME = OURS + BUILD, LIST = 'kept.json', AT_ONCE = 4;
const whole = name => new URL(name, registration.scope).href;

async function told(its) { for (const c of await clients.matchAll({ includeUncontrolled: true, type: 'window' })) c.postMessage(its); }

/** What an older build has, by what it adds up to. */
async function had() {
  const its = new Map();
  for (const name of await caches.keys()) {
    if (!name.startsWith(OURS) || name === NAME) continue;
    const cache = await caches.open(name), list = await (await cache.match(whole(LIST)))?.json() ?? {};
    for (const [file, [sum]] of Object.entries(list)) its.set(sum, [cache, whole(file)]);
  }
  return its;
}

async function keep() {
  const cache = await caches.open(NAME), old = await had(), left = Object.entries(KEEP), all = left.reduce((n, [, its]) => n + its[1], 0);
  let done = 0, last = 0;
  const came = n => { done += n; if (Date.now() - last > 200 || done === all) { last = Date.now(); told({ kept: Math.min(1, done / all) }); } };
  await Promise.all(Array.from({ length: AT_ONCE }, async () => {
    for (let next; (next = left.shift());) {
      const [name, [sum, bytes]] = next, url = whole(name), its = old.get(sum), same = await cache.match(url) ?? await its?.[0].match(its[1]);
      if (same) came(bytes);
      await cache.put(url, same ?? await fetched(url, sum, came));
    }
  }));
  await cache.put(whole(LIST), new Response(JSON.stringify(KEEP)));
}

/** A file, whole and right. `came` is told of the bytes as they come. */
async function fetched(url, sum, came) {
  for (let tries = 0; ; tries++) {
    let n = 0;
    try {
      const r = await fetch(url, { cache: tries ? 'reload' : 'no-cache' }), its = [];
      if (!r.ok) throw new Error(`${url}: ${r.status}`);
      for (const from = r.body.getReader(); ;) {
        const { done, value } = await from.read();
        if (done) break;
        its.push(value);
        n += value.length;
        came(value.length);
      }
      const body = await new Blob(its).arrayBuffer(), is = new Uint8Array(await crypto.subtle.digest('SHA-256', body));
      if (`sha256-${btoa(String.fromCharCode(...is))}` !== sum) throw new Error(`${url} isn't what it should be`);
      return new Response(body, { headers: { 'Content-Type': r.headers.get('Content-Type') ?? 'application/octet-stream' } });
    } catch (e) {
      came(-n);
      if (tries >= 4) throw e;
      await new Promise(done => setTimeout(done, 1000 * 2 ** tries));
    }
  }
}

addEventListener('install', e => e.waitUntil(keep()));
addEventListener('activate', e => e.waitUntil((async () => {
  for (const name of await caches.keys()) if (name.startsWith(OURS) && name !== NAME) await caches.delete(name);
  await clients.claim();
})()));
addEventListener('message', e => { if (e.data === 'go on') skipWaiting(); });

const KEPT = new Set(Object.keys(KEEP).map(whole));
addEventListener('fetch', e => {
  const url = e.request.url.split(/[?#]/)[0], name = url === registration.scope ? whole('index.html') : url;
  if (e.request.method !== 'GET' || !KEPT.has(name)) return;
  e.respondWith(caches.open(NAME).then(c => c.match(name)).then(r => r ?? fetch(e.request)));
});
