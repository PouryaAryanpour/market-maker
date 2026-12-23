'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const model=require('./data-model');
const {rotation,decision}=require('./rotation-model');
const observations=require('./stage5-fixture.json');
const fixture=require('./test-fixtures.json');
const input=()=>structuredClone({...fixture,...observations});
const at=Date.parse('2026-12-23T20:29:59Z');
const group=(r,id)=>r.groups.find(g=>g.id===id);
const evaluate=(f=input(),now=at)=>{const data=model.normalize(f,now),r=rotation(data.markets);return {data,r,d:decision(r,data.signal)}};
test('stage-4 endpoints with synthetic BTC reference: two explicitly named quote-currency baskets, no all-market ranking',()=>{
 const {r,d}=evaluate();assert.equal(r.kind,'relative_price_strength');assert.equal(r.flowEvidence,'unavailable');assert.equal(r.sameCloseTime,false);
 assert.deepEqual(group(r,'irt').keys,['usdt','gold18']);assert.deepEqual(group(r,'usd').keys,['silver','gold','oil','btc']);
 assert.deepEqual(r.excluded,['equal','spx','nq']);assert.equal(r.groups.length,2);
 for(const g of r.groups)for(const [i,w] of g.windows.slice(0,2).entries()){assert.equal(w.status,'comparable');assert.equal(w.endDate,'2026-12-22');assert.equal(w.baseDate,i===0?'2026-12-21':'2026-12-15');assert.equal(w.ranking.length,g.keys.length);}
 assert.equal(group(r,'irt').windows[2].status,'comparable');assert.equal(group(r,'irt').windows[2].baseDate,'2026-11-22');
 assert.equal(group(r,'usd').windows[2].status,'insufficient_data');assert.equal(group(r,'usd').windows[2].reason,'non_exact_window');assert.deepEqual(group(r,'usd').windows[2].ranking,[]);
 assert.equal(d.status,'research_only');assert.equal(d.tradeAssessment,'not_evaluated');assert.equal(d.entry,null);assert.equal(d.invalidation,null);assert.equal(d.risk,null);
 const usd=d.weekly.find(w=>w.currency==='USD');assert.equal(usd.strongest[0].key,'oil');assert.equal(usd.weakest[0].key,'silver');assert.equal(usd.spread,15.46);
});
test('exact source day boundary: stale USDT then stale BTC with no fabricated no-trade result',()=>{
 const before=evaluate(),tehran=evaluate(input(),Date.parse('2026-12-23T20:30:00Z')),utc=evaluate(input(),Date.parse('2026-12-24T00:00:00Z'));
 assert.equal(before.d.status,'research_only');assert.equal(tehran.data.markets.find(m=>m.key==='usdt').status,'stale');assert.equal(tehran.d.status,'partial_data');assert.equal(tehran.d.weekly[0].status,'insufficient_data');
 assert.ok(group(tehran.r,'irt').windows.every(w=>w.ranking.length===0));assert.equal(group(tehran.r,'usd').windows[1].status,'comparable');
 assert.equal(utc.data.markets.find(m=>m.key==='btc').status,'stale');assert.equal(utc.d.status,'insufficient_data');assert.ok(utc.r.groups.every(g=>g.windows.every(w=>w.ranking.length===0)));
 assert.equal(utc.d.tradeAssessment,'not_evaluated');assert.equal(utc.d.legacyTimeValid,0);
});
test('matching horizon numbers with different dates cannot be ranked',()=>{
 const {data}=evaluate();const rows=structuredClone(data.markets);const btc=rows.find(m=>m.key==='btc');btc.observedDate='2026-12-21';btc.returnWindows[1].baseDate='2026-12-14';btc.returnWindows[1].endDate='2026-12-21';
 const r=rotation(rows);assert.equal(group(r,'usd').windows[1].reason,'different_dates');assert.equal(group(r,'usd').windows[1].ranking.length,0);
});
test('missing member, missing horizon or duplicate identity fail the entire declared basket, not just one cell',()=>{
 const {data}=evaluate();const rows=structuredClone(data.markets);
 assert.equal(group(rotation(rows.filter(m=>m.key!=='gold')),'usd').windows[1].reason,'member_unavailable');
 rows.find(m=>m.key==='silver').returnWindows[1]=null;assert.equal(group(rotation(rows),'usd').windows[1].reason,'window_missing');
 assert.equal(group(rotation([...rows,rows.find(m=>m.key==='usdt')]),'irt').windows[1].reason,'member_unavailable');
});
test('ties follow two-decimal displayed return, including real zero; excluded assets cannot rank',()=>{
 const {data}=evaluate();const rows=structuredClone(data.markets);
 for(const [key,value] of [['silver',-0.001],['gold',0],['oil',2],['btc',1]]){const m=rows.find(r=>r.key===key);m.returns[1]=value;m.returnWindows[1].value=value;}
 const rank=group(rotation(rows),'usd').windows[1].ranking;
 assert.deepEqual(rank.map(r=>r.rank),[1,2,3,3]);assert.equal(rank[2].value,0);assert.equal(rank[3].value,0);
});
test('bad window dates or inconsistent return are not a prospective holding instruction',()=>{
 const {data}=evaluate();const rows=structuredClone(data.markets);const m=rows.find(r=>r.key==='btc');m.returnWindows[1].baseDate='2026-02-30';
 assert.equal(group(rotation(rows),'usd').windows[1].reason,'non_exact_window');
 const empty=rotation([]);assert.equal(decision(empty,{status:'checked',validCount:5}).status,'insufficient_data');assert.equal(decision(empty,{status:'checked',validCount:5}).tradeAssessment,'not_evaluated');
});

test('UI recheck is scheduled on each exact day cutoff, legacy expiry, or one-minute cap',()=>{
 const {nextFreshnessCheck}=require('./rotation-model');
 assert.equal(nextFreshnessCheck(Date.parse('2026-12-23T20:29:59.999Z'),null),1);
 assert.equal(nextFreshnessCheck(Date.parse('2026-12-23T23:59:59.900Z'),null),100);
 assert.equal(nextFreshnessCheck(Date.parse('2026-12-23T18:00:00Z'),'2026-12-23T18:00:02Z'),2000);
 assert.equal(nextFreshnessCheck(Date.parse('2026-12-23T20:30:00Z'),null),60000);
});
