const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const script = fs.readFileSync('credit_stress.js', 'utf8');
const fixture = JSON.parse(fs.readFileSync('data/credit_stress.json', 'utf8'));

async function render(data, now = '2026-12-18T00:00:00Z', ok = true) {
  function element() { return { textContent: '', children: [], style: {}, append(child) { this.children.push(child); } }; }
  const elements = Object.fromEntries(['credit-status','credit-delinquency','credit-standards'].map(id => [id, element()]));
  class Clock extends Date { constructor(...args) { super(...(args.length ? args : [now])); } }
  await vm.runInNewContext(script, {
    document: { getElementById: id => elements[id], createElement: element },
    Date: Clock, URL, fetch: async () => ({ ok, json: async () => data })
  });
  return elements;
}
test('real snapshot: two separate metrics and comparisons', async () => {
  const x = await render(fixture);
  assert.match(x['credit-delinquency'].textContent, /6\.87%.*7\.05%.*-0\.18 pp.*2026-11-10/);
  assert.match(x['credit-standards'].textContent, /\+4\.00%.*FRED 2026-Q4.*6\.70%.*-2\.70 pp.*2026-11-02/);
  assert.equal(x['credit-delinquency'].children.length, 1);
  assert.match(x['credit-status'].textContent, /manually verified/);
});
test('future verification is rejected', async () => {
  const x = await render(fixture, '2026-12-16T00:00:00Z');
  assert.match(x['credit-status'].textContent, /unavailable/);
});
test('future release, invalid numeric data, and missing source cannot create a usable metric', async () => {
  for (const change of [{ release_date:'2027-01-01' }, { value_pct:null }, { source_url:'javascript:alert(1)' }]) {
    const d = structuredClone(fixture);
    Object.assign(d.metrics.card_delinquency_flow, change);
    const x = await render(d);
    assert.match(x['credit-delinquency'].textContent, /unavailable/);
    assert.match(x['credit-standards'].textContent, /4\.00%/);
    assert.match(x['credit-status'].textContent, /incomplete data/);
  }
});
test('review overdue retains historical values with warning', async () => {
  const x = await render(fixture, '2027-04-15T00:00:00Z');
  assert.match(x['credit-status'].textContent, /historical snapshot; review needed/);
  assert.match(x['credit-delinquency'].textContent, /review overdue/);
});
test('fetch failure is explicit', async () => {
  const x = await render(null, undefined, false);
  assert.match(x['credit-status'].textContent, /unavailable/);
  assert.match(x['credit-standards'].textContent, /unavailable/);
});
