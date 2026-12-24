'use strict';
const {test}=require('node:test');const assert=require('node:assert/strict');const vm=require('node:vm');const fs=require('node:fs');const path=require('node:path');const model=require('./data-model.js');const rotation=require('./rotation-model.js');const reports=require('./report-model.js');
class El {constructor(tag){this.tagName=tag;this.children=[];this.textContent='';this.attrs={};this.className='';this.listeners={};this.value='';}addEventListener(k,v){this.listeners[k]=v;}append(...els){this.children.push(...els);}replaceChildren(...els){this.children=els;}setAttribute(k,v){this.attrs[k]=String(v);}}
const script=fs.readFileSync(path.join(__dirname,'dashboard.js'),'utf8');const fixture=()=>JSON.parse(fs.readFileSync(path.join(__dirname,'test-fixtures.json'),'utf8'));
async function render(available=true,now=Date.parse('2026-12-23T03:20:38Z'),extra={}){const ids={};const document={getElementById(id){return ids[id]??=new El('div');},createElement:t=>new El(t),createElementNS:(_,t)=>new El(t)};const f=fixture();const sources={'../market_history.json':f.global,'../iran_gold.json':f.domestic,'../data/usdt_daily.json':f.tether,'../data/treasury_yields.json':f.treasury,'../data/credit_stress.json':f.credit,'../signal.json':f.signal,...extra};const fetch=async u=>{if(!available)throw new Error('offline');return{ok:true,json:async()=>sources[u]};};vm.runInNewContext(script,{document,fetch,Intl,Date,MarketDashboardData:{normalize:v=>model.normalize(v,now)},MarketDashboardRotation:rotation,MarketDashboardReports:reports});await new Promise(r=>setImmediate(r));return ids;}
test('current snapshot: nine rows, missing horizons are not zero, real treasury curve and status',async()=>{const ids=await render();assert.equal(ids.markets.children.length,9);for(const index of [0,2,7])assert.deepEqual(ids.markets.children[index].children.slice(2,5).map(x=>x.textContent),['—','—','—']);assert.equal(ids.curve.children.filter(x=>x.tagName==='circle').length,4);assert.match(ids.slope.textContent,/bp$/);assert.match(ids['treasury-date'].textContent,/202\d-\d\d-\d\d/);assert.match(ids.markets.children[1].children[1].attrs.title,/TGJU/);assert.match(ids['signal-status'].textContent,/5 معتبر/);assert.equal(ids.rotation.children.length,8);assert.ok(ids.rotation.children.filter(r=>r.children.length===4).every(r=>r.children.slice(1).every(x=>x.textContent==='—')));assert.equal(ids['desk-status'].textContent,'داده کافی نیست');});
test('disconnected data and stale data: no fabricated returns or curve; no stale verdicts',async()=>{const ids=await render(false);assert.equal(ids.markets.children.length,9);assert.ok(ids.markets.children.every(r=>r.children.slice(2).every(x=>x.textContent==='—')));assert.equal(ids.curve.children.filter(x=>x.tagName==='circle').length,0);assert.match(ids['signal-status'].textContent,/تأیید نشده/);const expired=await render(true,Date.parse('2026-12-23T03:20:39Z'));assert.match(expired['signal-status'].textContent,/0 معتبر.*5 منقضی/);const old=await render(true,Date.parse('2026-12-29T12:00:00Z'));assert.equal(old.markets.children[1].children[1].children[1].textContent,'قدیمی');assert.ok(old.markets.children.every(r=>r.children.slice(2).every(x=>x.textContent==='—')));assert.equal(old.curve.children.filter(x=>x.tagName==='circle').length,0);});

test('new map renders actual close returns with asterisk for adjusted dates and blank unsupported markets',async()=>{
 const ids=await render(true);const gold=ids.markets.children[1].children;
 assert.equal(gold[2].textContent,'-1.45%');assert.equal(gold[4].textContent,'+2.27%*');assert.match(gold[4].attrs.title,/31 روز/);
 for(const i of [2,3,7])assert.deepEqual(ids.markets.children[i].children.slice(2,5).map(x=>x.textContent),['—','—','—']);
 const wallex={source:'wallex_udf_closing_minute',symbol:'USDTTMN',unit:'toman_per_usdt',date_basis:'Asia/Tehran',requested_end:'2026-12-22',fetched_at:'2026-12-23T01:00:00Z',closes:[{date:'2026-12-22',close:110},{date:'2026-12-21',close:100},{date:'2026-12-15',close:100},{date:'2026-11-22',close:100}]};
 const withWallex=await render(true,Date.parse('2026-12-23T03:20:38Z'),{'wallex-closes.json':wallex});assert.equal(withWallex.markets.children[0].children[2].textContent,'+10.00%');
});

test('stage 5 DOM: exact weekly ranking, USD thirty-day blank and unassessed trade status',async()=>{
 const f=require('./stage5-fixture.json'),extra={'wallex-closes.json':f.wallexCloses,'public-closes.json':f.publicCloses,'tgju-closes.json':f.tgjuCloses};
 const ids=await render(true,Date.parse('2026-12-23T20:29:59Z'),extra);
 assert.equal(ids.rotation.children.length,8);const rows=ids.rotation.children;
 assert.match(rows[1].children[2].textContent,/#1/);assert.match(rows[6].children[2].textContent,/#1/);
 for(const r of rows.slice(4))assert.equal(r.children[3].textContent,'—');
 assert.match(ids['rotation-summary'].children[1].textContent,/30 روز/);assert.match(ids['trade-assessment'].textContent,/ارزیابی نشده/);
 assert.equal(ids['desk-status'].textContent,'دادهٔ مقایسه‌ای معتبر');assert.equal(ids['weekly-clues'].children.length,2);
 const expired=await render(true,Date.parse('2026-12-23T20:30:00Z'),extra);assert.equal(expired['desk-status'].textContent,'دادهٔ مقایسه‌ای ناقص');
 assert.equal(expired.rotation.children[1].children[2].textContent,'—');assert.match(expired.rotation.children[6].children[2].textContent,/#1/);
});

test('unified report controls switch day/week and preserve frozen archive versus current view',async()=>{
 const f=require('./stage5-fixture.json'),extra={'wallex-closes.json':f.wallexCloses,'public-closes.json':f.publicCloses,'tgju-closes.json':f.tgjuCloses};
 const fixed=Date.parse('2026-12-23T20:29:59Z'),base=fixture();const data=model.normalize({...base,...f},fixed),r=rotation.rotation(data.markets);
 const bundle=reports.buildReports(data,r,rotation.decision(r,data.signal));extra['reports.json']={schema:reports.ARCHIVE,reports:[bundle]};
 const ids=await render(true,Date.parse('2026-12-23T20:30:00Z'),extra);
 assert.equal(ids['report-content'].children.length,3);assert.match(ids['report-meta'].textContent,/5 از 9/);
 assert.equal(ids['report-select'].children.length,2);
 ids['report-weekly'].listeners.click();assert.equal(ids['report-weekly'].attrs['aria-pressed'],'true');assert.match(ids['report-content'].children[0].children[1].textContent,/قدیمی/);
 ids['report-select'].value=bundle.reportDate;ids['report-select'].listeners.change();
 assert.match(ids['report-meta'].textContent,/گزارش ذخیره‌شده/);assert.match(ids['report-meta'].textContent,/6 از 9/);assert.match(ids['report-content'].children[0].children[1].textContent,/\+1\.03%/);
 assert.equal(ids.markets.children[0].children[2].textContent,'—'); // archive selection never rewinds the current market map.
 assert.match(ids['archive-status'].textContent,/1 ثبت واقعی/);
});

test('ETH is a supplemental row label with fresh values; stale data suppresses them',async()=>{
 const f=require('./stage5-fixture.json'),p=structuredClone(f.publicCloses);p.series.eth={...p.series.btc,symbol:'eth:PriceUSD'};
 const ids=await render(true,Date.parse('2026-12-23T20:29:59Z'),{'public-closes.json':p});
 assert.equal(ids.markets.children.length,9);assert.match(ids['eth-reference'].textContent,/ETH\/USD ref\..*1D .*7D .*30D /);
 const old=await render(true,Date.parse('2026-12-24T20:29:59Z'),{'public-closes.json':p});assert.match(old['eth-reference'].textContent,/قدیمی/);assert.doesNotMatch(old['eth-reference'].textContent,/%/);
});

test('private FRED daily price index histories appear in existing rows, not futures proxies',async()=>{
 const closes=[{date:'2026-12-22',close:110},{date:'2026-12-21',close:100},{date:'2026-12-15',close:100},{date:'2026-11-22',close:100}];
 const common={scope:'private_personal_research',license:'FRED-personal-noncommercial-only',date_basis:'America/New_York',unit:'index_points',fetched_at:'2026-12-23T12:00:00Z',closes};
 const p={schema:'public_daily_closes_v1',series:{spx:{...common,source:'S&P DJI via FRED',symbol:'SP500',meaning:'sp500_price_index_daily'},nq:{...common,source:'Nasdaq via FRED',symbol:'NASDAQ100',meaning:'nasdaq100_price_index_daily'}}};
 const ids=await render(true,Date.parse('2026-12-23T14:00:00Z'),{'public-closes.json':p});
 for(const i of [6,7])assert.deepEqual(ids.markets.children[i].children.slice(2,5).map(x=>x.textContent),['+10.00%','+10.00%','+10.00%']);
 assert.equal(ids.markets.children[2].children[2].textContent,'—');
});

test('stale private manual equal-weight sample is shown as history, never in the current report or market returns',async()=>{
 const p={schema:'public_daily_closes_v1',series:{equal:{source:'Servatmandi',source_url:'https://servatmandi.com/TsetmcIndex/Chart/67130298613737946',symbol:'67130298613737946',meaning:'tse_total_equal_weight_daily_index',unit:'index_points',scope:'private_personal_research',method:'manual_public_chart_sample',date_basis:'Asia/Tehran',fetched_at:'2026-12-24T15:00:52Z',closes:[{date:'2026-11-21',close:100},{date:'2026-12-14',close:100},{date:'2026-12-20',close:100},{date:'2026-12-21',close:110}]}}};
 const ids=await render(true,Date.parse('2026-12-24T15:20:00Z'),{'public-closes.json':p});
 const r=ids.markets.children[2].children;
 assert.deepEqual(r.slice(2,6).map(x=>x.textContent),['—','—','—','—']);
 assert.match(ids['equal-sample'].textContent,/2026-12-21.*1D \+10\.00%.*7D \+10\.00%.*30D \+10\.00%.*خارج از بازده جاری و گزارش/);
 assert.match(ids['report-content'].children[0].children[3].textContent,/شاخص هم‌وزن.*قدیمی/);
});
