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
 assert.equal(r.ready,false);assert.equal(r.coverage.daily,6);assert.ok(r.blockers.includes('explicit_publication_approval_missing'));assert.ok(r.blockers.includes('noncommercial_public_scope_unverified:Coin Metrics Community'));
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

test('pending CMC source is blocked in raw and archived data even when legacy policy is approved',()=>{
 const policy=structuredClone(require('./source-rights.json'));policy.public_release_approved=true;
 for(const [name,info] of Object.entries(policy.sources))if(name!=='CoinMarketCap Basic'){info.status='official_public';}
 const data=structuredClone(input);data.publicCloses.series.btc.source='CoinMarketCap Basic';
 const archived=require('./capture-report').capture(input,now);archived.daily.rows.find(r=>r.key==='btc').source='CoinMarketCap Basic';
 const checks={reportCoverageParity:true,browserVerified:true,scheduledCadenceVerified:true,historyReview:true,payloadReviewed:true,attributionVerified:true};
 const raw=preflight({input:data,archive:{schema:reports.ARCHIVE,reports:[]},policy,checks,now});
 assert.ok(raw.blockers.includes('source_rights_unverified:CoinMarketCap Basic'));assert.equal(raw.ready,false);
 const archive=preflight({input,archive:{schema:reports.ARCHIVE,reports:[archived]},policy,checks,now});
 assert.ok(archive.blockers.includes('source_rights_unverified:CoinMarketCap Basic'));
 assert.ok(!raw.shippedSources.includes('NASDAQ100'),'unused policy source is not an implicit data feed');
});
test('unknown or unclassified raw payloads fail closed and unused providers do not count',()=>{
 const result=preflight({input:{publicCloses:{series:{eth:{source:'Unrecognized Feed'},btc:{closes:[]}}}},archive:{schema:reports.ARCHIVE,reports:[]},additionalPayloads:{'extra.json':{data:{x:1}}},now});
 assert.ok(result.blockers.includes('source_rights_unverified:Unrecognized Feed'));
 assert.ok(result.blockers.includes('source_rights_unverified:<unlabeled>'));
 assert.ok(result.blockers.includes('source_rights_unverified:<unlabeled file:extra.json>'));
 assert.ok(result.blockers.includes('candidate_payload_review_pending'));
 assert.ok(!result.shippedSources.includes('Coin Metrics Community'));
});

test('FRED copyrighted index history can never pass the public gate based on personal scope alone',()=>{
 const data=structuredClone(input);data.publicCloses.series.spx={source:'S&P DJI via FRED',symbol:'SP500',scope:'private_personal_research'};
 data.publicCloses.series.nq={source:'Nasdaq via FRED',symbol:'NASDAQ100',scope:'private_personal_research'};
 const policy=structuredClone(require('./source-rights.json'));policy.public_release_approved=true;
 const r=preflight({input:data,archive:{schema:reports.ARCHIVE,reports:[]},policy,now});
 assert.ok(r.blockers.includes('personal_only_source_not_public:S&P DJI via FRED'));
 assert.ok(r.blockers.includes('personal_only_source_not_public:Nasdaq via FRED'));
 assert.equal(r.ready,false);
});

test('Servatmandi private manual chart sample is flagged in raw input even if it is stale and not rendered as current',()=>{
 const data=structuredClone(input);data.publicCloses.series.equal={source:'Servatmandi',symbol:'67130298613737946',scope:'private_personal_research',closes:[]};
 const policy=structuredClone(require('./source-rights.json'));policy.public_release_approved=true;
 const r=preflight({input:data,archive:{schema:reports.ARCHIVE,reports:[]},policy,now});
 assert.ok(r.shippedSources.includes('Servatmandi'));assert.ok(r.blockers.includes('source_rights_unverified:Servatmandi'));assert.equal(r.ready,false);
});
