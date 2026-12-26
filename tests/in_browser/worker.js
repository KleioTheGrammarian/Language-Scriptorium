// One file of tests in a Python of its own.
self.onmessage = async ({ data: { name, pyodide, code } }) => {
  try {
    const { loadPyodide } = await import(pyodide + 'pyodide.mjs'), py = await loadPyodide({ indexURL: pyodide });
    py.unpackArchive(code, 'zip', { extractDir: '/scriptorium' });
    py.runPython("import os, sys; os.chdir('/scriptorium'); sys.path.insert(0, '/scriptorium'); sys.dont_write_bytecode = True");
    postMessage(JSON.parse(py.pyimport('tests.in_browser.inside').run(name)));
  } catch (e) { postMessage({ bad: [['all of it', String(e?.message || e).slice(-3000)]] }); }
};
