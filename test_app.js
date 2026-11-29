// Runs the real index.html script in a stubbed browser (no dependencies): node test_app.js
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const read = f => fs.readFileSync(f, 'utf8');
const html = read('index.html');
const script = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).pop();
const catalogJSON = JSON.parse(read('kingpin-catalog.json'));

// Anything the page touches on the DOM returns a permissive stand-in.
const el = () => {
  const store = {};
  return new Proxy(function () {}, {
    get(_, k) {
      if (k in store) return store[k];
      if (k === 'open') return false;
      if (k === 'elements') return [];
      if (k === Symbol.toPrimitive) return () => '';
      return el();
    },
    set(_, k, v) { store[k] = v; return true; },
    apply() { return el(); }
  });
};

function boot(preload = {}, { online = true } = {}) {
  const data = new Map(Object.entries(preload));
  const ctx = vm.createContext({
    console, URL, Blob, setTimeout, alert() {}, confirm: () => true,
    localStorage: { getItem: k => (data.has(k) ? data.get(k) : null), setItem: (k, v) => data.set(k, String(v)) },
    document: { querySelector: () => el(), addEventListener() {}, createElement: () => el() },
    navigator: {}, location: { protocol: 'http:', hostname: 'example.test' },
    crypto: { randomUUID: () => 'id-' + Math.random() },
    fetch: online
      ? async () => ({ ok: true, json: async () => JSON.parse(JSON.stringify(catalogJSON)) })
      : async () => { throw new Error('offline'); }
  });
  ctx.window = ctx;
  vm.runInContext(read('covers.js'), ctx);
  vm.runInContext(script, ctx);
  const get = expr => vm.runInContext(expr, ctx);
  return { ctx, data, get, items: () => JSON.parse(data.get('relic-v1')) };
}
const settle = () => new Promise(r => setTimeout(r, 30));
const byId = (list, id) => list.find(x => x.id === id);

(async () => {
  // 1. Fresh browser, offline: seed catalogue + owner import must give the expected collection.
  {
    const app = boot({}, { online: false });
    await settle();
    const items = app.items();
    assert.strictEqual(items.length, catalogJSON.length, 'seeded the full inline catalogue');
    const owned = items.filter(x => x.status === 'Owned');
    assert.strictEqual(owned.length, 28, 'owner import marks 28 issues owned');
    const i44 = byId(items, 'kingpin-ahp-44');            // release 2019/2 -> issue (2019-2012)*6+2 = 44
    assert.deepStrictEqual([i44.status, i44.price, i44.release], ['Owned', '700', '2019/2']);
    const i80 = byId(items, 'kingpin-ahp-80');            // release 2025/2
    assert.deepStrictEqual([i80.status, i80.release], ['Owned', '2025/2']);
    assert.strictEqual(byId(items, 'kingpin-ahp-43').status, 'Missing'); // 2019/1 not owned
    assert.strictEqual(app.data.get('relic-owner-regular-v2'), '1');
    console.log('ok  fresh install migrates ownership');
  }

  // 2. Existing user: migration flag set -> user edits are never overwritten.
  {
    const seed = [{ id: 'kingpin-ahp-44', title: 'x', series: 'A Hihetetlen Pókember', number: '44', category: 'Comics', status: 'Missing', price: '' }];
    const app = boot({ 'relic-v1': JSON.stringify(seed), 'relic-kingpin-preview': '1', 'relic-owner-regular-v2': '1' }, { online: false });
    await settle();
    assert.strictEqual(byId(app.items(), 'kingpin-ahp-44').status, 'Missing');
    console.log('ok  migration does not rerun for existing users');
  }

  // 3. Sync: backfills originalPrice/release, respects a price the user cleared.
  {
    const mk = (n, extra = {}) => ({ id: 'kingpin-ahp-' + n, title: 't' + n, series: 'A Hihetetlen Pókember', number: String(n), category: 'Comics', status: 'Missing', ...extra });
    const seed = [mk(80), mk(81, { originalPrice: '' }), mk(82, { originalPrice: 999 })];
    const app = boot({ 'relic-v1': JSON.stringify(seed), 'relic-kingpin-preview': '1', 'relic-owner-regular-v2': '1' });
    await settle();
    const items = app.items();
    assert.strictEqual(byId(items, 'kingpin-ahp-80').originalPrice, 1290, 'backfilled from catalogue');
    assert.strictEqual(byId(items, 'kingpin-ahp-81').originalPrice, '', 'user-cleared value kept');
    assert.strictEqual(byId(items, 'kingpin-ahp-82').originalPrice, 999, 'user value kept');
    assert.ok(items.length >= catalogJSON.length, 'new catalogue rows added');
    console.log('ok  sync backfills without overwriting user data');
  }

  // 4. Data-driven prices and baked-in covers.
  {
    const app = boot({}, { online: false });
    await settle();
    assert.strictEqual(app.get("originalPriceOf({id:'kingpin-ahp-85',price:'700'})"), 1290);
    assert.strictEqual(app.get("originalPriceOf({id:'kingpin-ahp-5',price:'700'})"), '700');
    assert.strictEqual(app.get("originalPriceOf({id:'kingpin-ahp-85',originalPrice:500})"), 500);
    assert.strictEqual(app.get("coversFor({id:'kingpin-ahp-89'}).length"), 2);
    assert.strictEqual(app.get("coversFor({id:'kingpin-ahp-90'}).length"), 2);
    assert.ok(app.get("coversFor({id:'kingpin-ahp-1'})[0]").startsWith('covers/'));
    console.log('ok  prices and covers resolve from data');
  }
  console.log('all app tests passed');
})().catch(e => { console.error(e); process.exit(1); });
