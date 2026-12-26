// One file of tests, in a Python of its own or, if they're JavaScript's, as they are.
import { Files } from '../../phone/files.js';
import { mount } from '../../phone/mount.js';

/** The tests in a file of JavaScript, and what came of them. */
async function ours(name) {
  const { tests } = await import(`./${name}.js`), bad = [];
  for (const [about, test] of Object.entries(tests)) { try { await test(); } catch (e) { bad.push([about, String(e?.stack || e).slice(0, 3000)]); } }
  return { ran: Object.keys(tests).length, bad };
}

/** Python's tests, with the files they make in memory or (`stored`) in the browser's storage, as the phone app has them. */
async function pythons(name, pyodide, code, stored) {
  const { loadPyodide } = await import(pyodide + 'pyodide.mjs'), py = await loadPyodide({ indexURL: pyodide });
  py.unpackArchive(code, 'zip', { extractDir: '/scriptorium' });
  py.runPython("import os, sys; os.chdir('/scriptorium'); sys.path.insert(0, '/scriptorium'); sys.dont_write_bytecode = True");
  if (!stored) return JSON.parse(py.pyimport('tests.in_browser.inside').run(name));
  const root = await navigator.storage.getDirectory(), files = await Files.open(await root.getDirectoryHandle(name, { create: true }), 60);
  mount(py.FS, files, '/stored');
  py.runPython("import tempfile; tempfile.tempdir = '/stored'");
  const its = JSON.parse(py.pyimport('tests.in_browser.inside').run(name));
  files.close();
  await Files.forget(root, name);
  return its;
}

self.onmessage = async ({ data: { name, pyodide, code, stored } }) => {
  try { postMessage(name.startsWith('test_') ? await ours(name) : await pythons(name, pyodide, code, stored)); }
  catch (e) { postMessage({ bad: [['all of it', String(e?.message || e).slice(-3000)]] }); }
};
