// On-device storage. Offers the small part of the claude.ai artifact database that index.html uses,
// kept in localStorage with one key per document ("lift:logs/w01d1").
(() => {
  const PRE = 'lift:';
  const OK_PATH = /^(settings\/main|blocks\/[1-3]|logs\/w\d\dd[1-5]|checkins\/w\d\d)$/;
  const paths = () => Object.keys(localStorage).filter(k => k.startsWith(PRE)).map(k => k.slice(PRE.length));
  const read = p => JSON.parse(localStorage.getItem(PRE + p));
  const isObj = v => !!v && typeof v === 'object' && !Array.isArray(v);

  const db = {
    doc: path => ({ set: async data => localStorage.setItem(PRE + path, JSON.stringify(data)) }),
    collection: name => ({
      limit: () => ({
        onSnapshot: (next, fail) => setTimeout(() => {
          let docs;
          try {
            docs = paths().filter(p => p.startsWith(name + '/')).map(p => {
              const data = read(p);
              return { id: p.slice(name.length + 1), exists: true, data: () => data };
            });
          } catch (e) { fail && fail(e); return; }
          next({ metadata: { fromCache: false }, docs });
        }, 0)
      })
    })
  };
  // smoke_test.py installs its own fake database first, so leave that one alone.
  if (!window.claude) window.claude = { use: async name => (name === 'db' ? db : null) };

  window.liftBackup = {
    async save() {
      const docs = Object.fromEntries(paths().map(p => [p, read(p)]));
      const text = JSON.stringify({ app: 'lift-tracker', version: 1, exported: new Date().toISOString(), docs }, null, 1);
      const d = new Date(), pad = n => String(n).padStart(2, '0');
      const name = `lift-log-${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
      for (const [ext, type] of [['json', 'application/json'], ['txt', 'text/plain']]) {
        const files = [new File([text], `${name}.${ext}`, { type })];
        if (navigator.canShare && navigator.canShare({ files })) {
          try { await navigator.share({ files }); return 'Backup shared.'; }
          catch (e) { if (e.name === 'AbortError') return 'Backup cancelled.'; }
        }
      }
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
      a.download = name + '.json';
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 60000);
      return 'Backup downloaded.';
    },
    // Checks the whole file before anything is touched.
    parse(text) {
      let f;
      try { f = JSON.parse(text); } catch (e) { throw new Error('That file is not a lift log backup.'); }
      if (!isObj(f) || f.app !== 'lift-tracker' || !isObj(f.docs)) throw new Error('That file is not a lift log backup.');
      for (const [p, d] of Object.entries(f.docs)) if (!OK_PATH.test(p) || !isObj(d)) throw new Error('That backup has an entry this app does not recognise.');
      return f;
    },
    // Replaces the log, and puts the old one back if a write fails.
    restore(f) {
      const old = Object.fromEntries(paths().map(p => [p, localStorage.getItem(PRE + p)]));
      const clear = () => paths().forEach(p => localStorage.removeItem(PRE + p));
      try {
        clear();
        for (const [p, d] of Object.entries(f.docs)) localStorage.setItem(PRE + p, JSON.stringify(d));
      } catch (e) {
        clear();
        for (const p in old) localStorage.setItem(PRE + p, old[p]);
        throw new Error('That backup did not fit, so your log was left as it was.');
      }
    }
  };

  if (location.protocol.startsWith('http')) {
    if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(e => console.warn('Offline mode unavailable', e));
  }
})();
