/* Run with node --test test_signal_ui.js (no browser dependency). */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync(require('node:path').join(__dirname, 'app.js'), 'utf8');
const start = Date.parse('2026-12-16T10:00:00Z');

async function load(data) {
  let now = start;
  const selectors = Object.fromEntries(['.verdict', '.conf', '.signal-note'].map(k => [k, {}]));
  const attributes = {};
  const elements = {};
  const intervals = [];
  const card = {
    querySelector: key => selectors[key],
    getAttribute: () => 'asset_gold',
    setAttribute: (key, value) => { attributes[key] = value; }
  };
  class FakeDate extends Date { static now() { return now; } }
  vm.runInNewContext(source, {
    document: {
      querySelectorAll: () => [card],
      getElementById: k => elements[k] || (elements[k] = { setAttribute() {} })
    },
    Date: FakeDate, Intl,
    setInterval: (f, delay) => intervals.push({ f, delay }),
    fetch: async url => {
      if (!url.startsWith('signal.json') || data === undefined) return { ok: false, status: 404 };
      return { ok: true, json: async () => data };
    },
  });
  await new Promise(resolve => setImmediate(resolve));
  return {
    verdict: () => selectors['.verdict'].textContent,
    badge: () => selectors['.conf'].textContent,
    state: () => attributes['data-state'],
    expire: () => { now += 60_000; intervals.find(x => x.delay === 15_000).f(); },
  };
}

function snapshot(verdict, coverage, deadline) {
  return { schema_version: 2, asset_gold: {
    verdict, data_coverage: coverage,
    valid_until: deadline == null ? null : new Date(deadline).toISOString()
  } };
}

test('expired, missing and legacy snapshots never render their verdict', async () => {
  for (const data of [snapshot('SELL', .95, start), undefined,
    { asset_gold: { verdict: 'SELL', confidence: .95 } }]) {
    const ui = await load(data);
    assert.equal(ui.verdict(), 'داده کافی نیست');
    assert.equal(ui.state(), 'error');
    assert.equal(ui.badge(), '');
  }
});

test('fresh HOLD is distinct from insufficient data and shows coverage', async () => {
  const ui = await load(snapshot('HOLD', .95, start + 60_000));
  assert.equal(ui.verdict(), 'HOLD');
  assert.equal(ui.badge(), 'پوشش داده: 95٪');
  const missing = await load(snapshot('INSUFFICIENT_DATA', 0, null));
  assert.equal(missing.verdict(), 'داده کافی نیست');
  assert.equal(missing.badge(), 'پوشش داده: 0٪');
});

test('a loaded BUY disappears at expiry without receiving new JSON', async () => {
  const ui = await load(snapshot('BUY', .75, start + 60_000));
  assert.equal(ui.verdict(), 'BUY');
  ui.expire();
  assert.equal(ui.verdict(), 'داده کافی نیست');
  assert.equal(ui.badge(), '');
});
