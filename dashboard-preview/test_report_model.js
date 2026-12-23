'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const adapter=require('./data-model'),rotation=require('./rotation-model'),reports=require('./report-model');
const snapshots=require('./stage5-fixture.json'),base=require('./test-fixtures.json'),capture=require('./capture-report');
const now=Date.parse('2026-12-23T20:29:59Z'),after=Date.parse('2026-12-23T20:30:00Z');
const make=(time=now)=>capture.capture(structuredClone({...base,...snapshots}),time);
test('one daily and weekly report using exact same six-market validated records, same data time and distinct currencies',()=>{
 const r=make();assert.equal(r.reportDate,'2026-12-23');assert.equal(r.daily.available,6);assert.equal(r.weekly.available,6);
 assert.equal(r.daily.rows.find(m=>m.key==='usdt').value,1.08);assert.equal(r.weekly.rows.find(m=>m.key==='usdt').value,1.03);
 assert.deepEqual(r.weekly.groups.map(g=>g.currency),['IRT','USD']);assert.equal(r.weekly.groups[1].strongest[0].key,'oil');assert.equal(r.weekly.groups[1].spread,15.46);
 assert.equal(r.macro.treasury.source,'US Treasury');assert.equal(r.macro.treasury.spread10y3m,57);assert.equal(r.macro.treasury.changes,'not_available');assert.equal(r.macro.credit.period,'2026-Q3');assert.equal(r.tradeAssessment,'not_evaluated');assert.equal(r.flowEvidence,'unavailable');
 assert.ok(reports.validBundle(r,now));
});
test('stale or absent inputs do not become zero or a valid group; individual fresh rows remain',()=>{
 const r=make(after);assert.equal(r.reportDate,'2026-12-24');assert.equal(r.daily.available,5);const u=r.daily.rows.find(m=>m.key==='usdt');assert.equal(u.value,null);assert.equal(u.status,'stale');assert.equal(r.daily.groups[0].status,'insufficient_data');assert.equal(r.weekly.groups[1].status,'comparable');
 const off=capture.capture({},after);assert.equal(off.daily.available,0);assert.ok(off.daily.rows.every(m=>m.value===null));assert.equal(off.macro.treasury.yields,null);assert.equal(off.tradeAssessment,'not_evaluated');assert.ok(reports.validBundle(off,after));
});
test('one immutable report per Tehran date, no overwrite or retrospective capture',()=>{
 const first=make(),empty={schema:reports.ARCHIVE,reports:[]};let a=reports.appendReport(empty,first,now);assert.equal(a.added,true);assert.equal(a.archive.reports.length,1);
 let duplicate=reports.appendReport(a.archive,first,now);assert.equal(duplicate.added,false);assert.equal(duplicate.archive,a.archive);
 assert.throws(()=>reports.appendReport(a.archive,first,after),/noncurrent/);
 const second=make(after);const b=reports.appendReport(a.archive,second,after);assert.equal(b.added,true);assert.equal(b.archive.reports.length,2);assert.deepEqual(b.archive.reports[1],first);
 assert.equal(reports.archiveEntries(b.archive,after).length,2);
});
test('archive rejects future timestamps, tampered returns, missing schema, and duplicate dates',()=>{
 const r=make();const archive={schema:reports.ARCHIVE,reports:[r]};assert.equal(reports.archiveEntries(archive,now-1).length,0);
 const tampered=structuredClone(r);tampered.weekly.groups[1].spread=999;assert.equal(reports.validBundle(tampered,now),false);
 const dup={schema:reports.ARCHIVE,reports:[r,r]};assert.deepEqual(reports.archiveEntries(dup,now),[]);assert.throws(()=>reports.appendReport(dup,r,now),/archive invalid/);
 assert.throws(()=>reports.appendReport({schema:'wrong',reports:[]},r,now),/archive invalid/);
});
test('verified archive date never changes when loaded at a later actual time',()=>{
 const r=make(),archive={schema:reports.ARCHIVE,reports:[r]};const later=Date.parse('2026-12-29T12:00:00Z');assert.deepEqual(reports.archiveEntries(archive,later)[0],r);const current=make(later);assert.equal(current.daily.available,0);assert.equal(current.weekly.groups[1].status,'insufficient_data');
});
