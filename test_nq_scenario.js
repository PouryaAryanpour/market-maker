/* Run with node --test test_nq_scenario.js (no browser dependency). */
const test = require('node:test');
const assert = require('node:assert/strict');
const { assessNqScenario } = require('./nq_scenario.js');

const NOW = Date.parse('2026-12-19T12:15:00Z');
const goodMarket = () => ({
  fetchedAt: new Date(NOW - 3600000).toISOString(),
  complete: 'true',
});
const input = (overrides = {}) => ({
  contract: 'NQH27',
  side: 'up',
  confirm: '21000.00',
  invalidate: '20900.00',
  price: '21025.25',
  closed: new Date(NOW - 15 * 60000).toISOString(), // 12:00Z, quarter-aligned, 15m old
  ...overrides,
});
const assess = (overrides, market = goodMarket(), eventKnown = true) =>
  assessNqScenario(input(overrides), NOW, market, eventKnown);

const CONFIRMED = 'Confirmation level met on the entered close · not a trade signal';
const INVALIDATED = 'Invalidated · entered close reached the invalidation level';
const NOT_REACHED = 'Wait · entered close has not reached the confirmation level';
const BAD_CONTRACT = 'Wait · enter a dated NQ contract such as NQH27';
const BAD_LEVELS = 'Wait · enter direction, confirmation, invalidation and close in 0.25-point increments';
const CONFLICT = 'Wait · confirmation and invalidation levels conflict';
const BAD_CANDLE = 'Wait · enter a completed quarter-hour candle less than 30 minutes old';
const BAD_MARKET = 'Wait · market context is missing, incomplete or stale';
const NO_EVENT = 'Wait · no verified upcoming event in the saved calendar';

test('upside confirmation met on the entered close', () => {
  assert.equal(assess(), CONFIRMED);
});

test('lowercase contract code is accepted', () => {
  assert.equal(assess({ contract: 'nqh27' }), CONFIRMED);
});

test('upside close below confirmation waits', () => {
  assert.equal(assess({ price: '20950.00' }), NOT_REACHED);
});

test('upside close at invalidation is invalidated', () => {
  assert.equal(assess({ price: '20900.00' }), INVALIDATED);
});

test('downside confirmation met on the entered close', () => {
  assert.equal(assess({ side: 'down', confirm: '20900.00', invalidate: '21000.00', price: '20875.00' }), CONFIRMED);
});

test('downside close above confirmation waits', () => {
  assert.equal(assess({ side: 'down', confirm: '20900.00', invalidate: '21000.00', price: '20950.00' }), NOT_REACHED);
});

test('downside close at invalidation is invalidated', () => {
  assert.equal(assess({ side: 'down', confirm: '20900.00', invalidate: '21000.00', price: '21000.00' }), INVALIDATED);
});

test('non-contract symbols are rejected', () => {
  assert.equal(assess({ contract: 'NDX' }), BAD_CONTRACT);
  assert.equal(assess({ contract: 'NQH2027' }), BAD_CONTRACT);
  assert.equal(assess({ contract: '' }), BAD_CONTRACT);
});

test('levels must be positive quarter-point increments with a direction', () => {
  assert.equal(assess({ confirm: '21000.13' }), BAD_LEVELS);
  assert.equal(assess({ price: '-5' }), BAD_LEVELS);
  assert.equal(assess({ side: '' }), BAD_LEVELS);
  assert.equal(assess({ confirm: '' }), BAD_LEVELS);
});

test('conflicting confirmation and invalidation levels wait', () => {
  assert.equal(assess({ invalidate: '21050.00' }), CONFLICT);
  assert.equal(assess({ side: 'down', confirm: '21000.00', invalidate: '20900.00' }), CONFLICT);
});

test('candle must be completed, quarter-aligned and under 30 minutes old', () => {
  // 11:30Z: quarter-aligned but 45 minutes old.
  assert.equal(assess({ closed: new Date(NOW - 45 * 60000).toISOString() }), BAD_CANDLE);
  // 12:07Z: fresh but not a quarter-hour close.
  assert.equal(assess({ closed: new Date(NOW - 8 * 60000).toISOString() }), BAD_CANDLE);
  // 12:30Z: quarter-aligned but in the future.
  assert.equal(assess({ closed: new Date(NOW + 15 * 60000).toISOString() }), BAD_CANDLE);
});

test('incomplete or stale market context blocks confirmation', () => {
  assert.equal(assess({}, { ...goodMarket(), complete: 'false' }), BAD_MARKET);
  assert.equal(assess({}, { fetchedAt: new Date(NOW - 97 * 3600000).toISOString(), complete: 'true' }), BAD_MARKET);
  assert.equal(assess({}, { fetchedAt: 'not-a-date', complete: 'true' }), BAD_MARKET);
});

test('unknown upcoming event blocks confirmation even when reached', () => {
  assert.equal(assess({}, goodMarket(), false), NO_EVENT);
});
