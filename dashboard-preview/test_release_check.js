'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {schedulePlan,preflight,SLOTS}=require('./release-check');
const input={...require('./test-fixtures.json'),...require('./stage5-fixture.json')};
const reports=require('./report-model');
const now=Date.parse('2026-12-23T20:29:59Z');
test('candidate schedule: two original slots, archive once only in noon window, manual/late runs never backfill',()=>{
 const mid=schedulePlan('schedule',SLOTS.midnight,Date.parse('2026-12-23T20:30:00Z'));
 assert.deepEqual(mid,{refresh:true,capture:false,reason:null});
 const noon=schedulePlan('schedule',SLOTS.noon,Date.parse('2026-12-24T08:30:00Z'));
 assert.deepEqual(noon,{refresh:true,capture:true,reason:null});
 assert.equal(schedulePlan('schedule',SLOTS.noon,Date.parse('2026-12-24T15:00:00Z')).capture,false);
 assert.equal(schedulePlan('workflow_dispatch',SLOTS.noon,Date.parse('2026-12-24T08:30:00Z')).refresh,false);
});
test('release gate refuses unknown rights, incomplete report/market coverage and unverified deployment',()=>{
 const r=preflight({input,archive:{schema:reports.ARCHIVE,reports:[]},now});
 assert.equal(r.ready,false);assert.equal(r.coverage.daily,6);assert.ok(r.blockers.includes('explicit_publication_approval_missing'));assert.ok(r.blockers.includes('noncommercial_scope_unconfirmed:Coin Metrics Community'));
 assert.ok(r.blockers.includes('source_rights_unverified:TGJU'));assert.ok(r.blockers.includes('market_history_coverage_incomplete'));assert.ok(r.blockers.includes('legacy_report_coverage_incomplete'));assert.ok(r.blockers.includes('public_archive_has_no_valid_capture'));
});
test('restricted Coinbase source is rejected even when previous snapshot still exists',()=>{
 const data=structuredClone(input);data.publicCloses.series.btc={source:'Coinbase Exchange',symbol:'BTC-USD',date_basis:'UTC',fetched_at:'2026-12-23T01:00:00Z',closes:[{date:'2026-12-22',close:110}]};
 const r=preflight({input:data,archive:{schema:reports.ARCHIVE,reports:[]},now});
 assert.ok(r.blockers.includes('restricted_coinbase_source'));assert.equal(r.sourceStatus.find(x=>x.key==='btc').status,'not_connected');
});

test('archived restricted source cannot be redisplayed through the archive UI',()=>{
 const capture=require('./capture-report');const privateFixture=capture.capture(input,now);privateFixture.daily.rows.find(r=>r.key==='btc').source='Coinbase Exchange';
 assert.equal(reports.validBundle(privateFixture,now),false);assert.deepEqual(reports.archiveEntries({schema:reports.ARCHIVE,reports:[privateFixture]},now),[]);
});
