'use strict';
const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const {normalize,timestamp,dayNumber,calendarReturns,SIGNAL_KEYS}=require('./data-model.js');
// Fixed Dec 23 observation fixture, independent of later GitHub refresh runs.
const fixtures=()=>JSON.parse(fs.readFileSync(path.join(__dirname,'test-fixtures.json'),'utf8'));
const before=Date.parse('2026-12-23T03:20:38Z'),boundary=before+1000, row=(m,k)=>m.markets.find(x=>x.key===k);
test('current fixture normalizes nine rows and preserves precision, provenance and source horizons',()=>{const m=normalize(fixtures(),before);assert.equal(m.markets.length,9);assert.equal(row(m,'gold18').precision,'date');assert.equal(row(m,'gold18').observedAt,null);assert.equal(row(m,'gold18').status,'dated');assert.equal(row(m,'silver').precision,'daily_bar_timestamp');assert.ok(row(m,'silver').receivedAt);assert.equal(row(m,'usdt').precision,'trade_timestamp');assert.deepEqual(row(m,'usdt').returns,[null,null,null]);assert.equal(row(m,'nq').status,'not_connected');assert.equal(row(m,'equal').status,'not_connected');assert.equal(m.treasury.yields.length,4);assert.equal(m.credit.verifiedOn,'2026-12-17');});
test('all five stored verdicts expire exactly at published cutoff without exposure of verdict or score',()=>{const a=normalize(fixtures(),before).signal,b=normalize(fixtures(),boundary).signal;assert.equal(a.validCount,5);assert.equal(a.nextExpiry,'2026-12-23T03:20:39.000Z');assert.equal(b.validCount,0);assert.equal(b.expiredCount,5);assert.equal(b.nextExpiry,null);assert.equal(b.earliestExpiry,'2026-12-23T03:20:39.000Z');assert.equal('verdict' in b,false);assert.equal('score' in b,false);});
test('future, malformed, naive and inconsistent timestamps fail closed',()=>{assert.equal(dayNumber('2026-02-30'),null);assert.equal(timestamp('2026-12-23T03:20:38'),null);assert.equal(timestamp('2026-12-23T24:00:00Z'),null);let f=fixtures();f.global.series.silver.bar_at='2026-12-24T00:00:00Z';f.domestic.instruments.gold18.last_date='2026-02-30';f.tether.observations['2026-12-22'].observed_at='2026-12-21T20:01:44Z';f.treasury.fetched_at='2026-12-21T00:00:00Z';f.signal.generated_at='2026-12-24T00:00:00Z';const m=normalize(f,before);for(const k of ['silver','gold18','usdt']) {assert.equal(row(m,k).status,'unverified');assert.ok(row(m,k).returns.every(x=>x===null));}assert.equal(m.treasury.status,'unverified');assert.equal(m.treasury.yields,null);assert.equal(m.signal.validCount,0);});
test('older source observations are not rescued by a newer fetch; zero return remains an actual zero only when dated',()=>{const f=fixtures();f.domestic.close_history.gold18.find(r=>r.date==='2026-12-19').close=f.domestic.instruments.gold18.last;assert.equal(row(normalize(f,before),'gold18').returns[0],0);const now=Date.parse('2026-12-29T12:00:00Z');f.global.fetched_at=new Date(now).toISOString();f.domestic.fetched_at=new Date(now).toISOString();f.tether.updated_at=new Date(now).toISOString();f.treasury.fetched_at=new Date(now).toISOString();const m=normalize(f,now);for(const k of ['silver','gold18','usdt']){assert.equal(row(m,k).status,'stale');assert.ok(row(m,k).returns.every(x=>x===null));}assert.equal(m.treasury.status,'stale');});
test('missing or partial feeds stay missing; other sources survive; credit review expiry is independent',()=>{const f=fixtures();delete f.global;const m=normalize(f,before);assert.equal(row(m,'silver').status,'missing');assert.equal(m.treasury.status,'dated');assert.equal(m.credit.status,'dated');const empty=normalize({},before);assert.equal(empty.signal.validCount,0);assert.equal(empty.treasury.yields,null);assert.ok(empty.markets.every(r=>r.returns.every(x=>x===null)));assert.equal(normalize(f,Date.parse('2027-04-17T17:00:00Z')).credit.status,'stale');});
test('invalid signal fields or source values do not become valid',()=>{const f=fixtures();f.signal.asset_dollar.data_coverage='1';f.signal.asset_gold.valid_until='bad';f.signal.asset_coin.verdict='INSUFFICIENT_DATA';f.signal.asset_meshgal.valid_until=f.signal.generated_at;f.global.series.gold.chg_5d_pct='1.25';f.domestic.instruments.gold18.last=null;const m=normalize(f,before);assert.equal(m.signal.validCount,1);assert.equal(m.signal.unavailableCount,4);assert.equal(row(m,'silver').returns[0],null);assert.equal(row(m,'gold18').status,'unverified');});

test('calendar windows use actual base date; no forward fill, no zero for absent dates or conflicting data',()=>{
 const rows=[{date:'2026-12-22',close:110},{date:'2026-12-21',close:100},{date:'2026-12-14',close:100},{date:'2026-11-21',close:100}];
 const r=calendarReturns(rows,'2026-12-22',3);
 assert.deepEqual(r.returnWindows.map(w=>w.actualDays),[1,8,31]);assert.ok(r.returns.every(v=>Math.abs(v-10)<1e-8));
 assert.deepEqual(calendarReturns(rows,'2026-12-22',0).returns.map(v=>v===null),[false,true,true]);
 assert.ok(calendarReturns([...rows,{date:'2026-12-21',close:99}],'2026-12-22',3).returns.every(v=>v===null));
 assert.ok(calendarReturns([...rows,{date:'2026-12-23',close:99}],'2026-12-22',3).returns.every(v=>v===null));
});
test('Wallex exact daily endpoints: not the latest-trade snapshots; no stale-yesterday fallback',()=>{
 const f=fixtures(),stamp='2026-12-23T01:00:00Z';f.wallexCloses={source:'wallex_udf_closing_minute',symbol:'USDTTMN',unit:'toman_per_usdt',date_basis:'Asia/Tehran',requested_end:'2026-12-22',fetched_at:stamp,closes:[{date:'2026-12-22',close:110},{date:'2026-12-21',close:100},{date:'2026-12-15',close:100},{date:'2026-11-22',close:100}]};
 const r=row(normalize(f,before),'usdt');assert.ok(r.returns.every(v=>Math.abs(v-10)<1e-8));assert.equal(r.aboveMa20,null);
 assert.equal(row(normalize(f,before+86400000),'usdt').status,'stale');f.wallexCloses.closes.push({date:'2026-12-23',close:110});assert.equal(row(normalize(f,before),'usdt').status,'unverified');
});
test('Coin Metrics NC reference is explicit; Coinbase and wrong quote are rejected',()=>{
 const f=fixtures();const closes=[{date:'2026-12-22',close:110},{date:'2026-12-21',close:100},{date:'2026-12-15',close:100},{date:'2026-11-22',close:100}];
 f.publicCloses={schema:'public_daily_closes_v1',series:{btc:{source:'Coin Metrics Community',symbol:'btc:PriceUSD',license:'CC-BY-NC-4.0',date_basis:'UTC',fetched_at:'2026-12-23T01:00:00Z',closes},oil:{source:'EIA via FRED',symbol:'DCOILWTICO',date_basis:'America/New_York',fetched_at:'2026-12-23T01:00:00Z',closes:[{date:'2026-12-15',close:80}]}}};
 assert.ok(row(normalize(f,before),'btc').returns.every(v=>Math.abs(v-10)<1e-8));assert.equal(row(normalize(f,before),'oil').status,'stale');
 f.publicCloses.series.btc.symbol='BTC-USDT';assert.equal(row(normalize(f,before),'btc').status,'not_connected');f.publicCloses.series.btc={source:'Coinbase Exchange',symbol:'BTC-USD',date_basis:'UTC',fetched_at:'2026-12-23T01:00:00Z',closes};assert.equal(row(normalize(f,before),'btc').reason,'provider_rights_unverified');
});
test('TradingView discards in-progress newest bar, prevents duplicate dates and invalid close',()=>{
 const {completedBars}=require('./fetch-global-closes');const t=Date.parse('2026-12-20T00:00:00Z')/1000;const periods=[{time:t+172800,close:999},{time:t+86400,close:102},{time:t,close:100}];const r=completedBars(periods,'2026-12-22T01:00:00Z');assert.equal(r.closes.length,2);assert.equal(r.closes.at(-1).close,102);assert.throws(()=>completedBars([...periods,{time:t,close:103}],'2026-12-22T01:00:00Z'));assert.throws(()=>completedBars([...periods,{time:t+3600,close:100}],'2026-12-22T01:00:00Z'));
});

test('isolated last-good TGJU archive survives missing production source without claiming fresh receipts',()=>{
 const f=fixtures();const original=f.domestic;f.domestic={fetched_at:'2026-12-23T01:00:00Z',instruments:{},close_history:{}};
 f.tgjuCloses={source:'tgju_archive_close',date_basis:'Asia/Tehran',series:{gold18:{symbol:'geram18',unit:'toman_per_gram_18k',fetched_at:original.fetched_at,closes:original.close_history.gold18}}};
 const r=row(normalize(f,before),'gold18');assert.equal(r.receivedAt,original.fetched_at);assert.ok(r.returns.every(v=>Number.isFinite(v)));
 assert.equal(row(normalize(f,Date.parse('2026-12-29T12:00:00Z')),'gold18').status,'stale');
});

test('direct EIA daily spot series does not impersonate futures or an old FRED source',()=>{
 const f=fixtures();const closes=[{date:'2026-12-22',close:86.64},{date:'2026-12-21',close:84.47},{date:'2026-12-15',close:77.73},{date:'2026-11-20',close:87.59}];
 f.publicCloses={schema:'public_daily_closes_v1',series:{oil:{source:'EIA',symbol:'RWTC',date_basis:'America/New_York',fetched_at:'2026-12-23T09:00:00Z',closes}}};
 const r=row(normalize(f,Date.parse('2026-12-23T10:00:00Z')),'oil');assert.equal(r.source,'EIA');assert.ok(r.returns.every(Number.isFinite));assert.equal(r.returnWindows[2].actualDays,32);
 f.publicCloses.series.oil.symbol='NYMEX:CL1!';assert.equal(row(normalize(f,Date.parse('2026-12-23T10:00:00Z')),'oil').status,'missing');
});
test('index archive remains excluded until publication rights are verified',()=>{
 const f=fixtures();f.globalCloses={source:'tradingview_completed_daily',date_basis:'UTC bar start date',series:{spx:{symbol:'SP:SPX',fetched_at:'2026-12-23T01:00:00Z',newest_bar_at:'2026-12-23T00:00:00Z',closes:[{date:'2026-12-22',close:110,bar_at:'2026-12-22T00:00:00Z'},{date:'2026-12-21',close:100,bar_at:'2026-12-21T00:00:00Z'}]}}};
 const r=row(normalize(f,before),'spx');assert.ok(r.returns.every(v=>v===null));assert.equal(r.reason,'index_history_permission_unverified');
});

test('ETH supplementary reference uses exact windows, not a tenth report market, and expires with missing yesterday',()=>{
 const f=fixtures(),closes=[{date:'2026-12-22',close:110},{date:'2026-12-21',close:100},{date:'2026-12-15',close:100},{date:'2026-11-22',close:100}];
 f.publicCloses={schema:'public_daily_closes_v1',series:{eth:{source:'Coin Metrics Community',symbol:'eth:PriceUSD',license:'CC-BY-NC-4.0',date_basis:'UTC',fetched_at:'2026-12-23T01:00:00Z',closes}}};
 const m=normalize(f,before);assert.equal(m.markets.length,9);assert.ok(m.cryptoSupplement.returns.every(v=>Math.abs(v-10)<1e-8));
 assert.equal(normalize(f,before+86400000).cryptoSupplement.status,'stale');assert.ok(normalize(f,before+86400000).cryptoSupplement.returns.every(v=>v===null));
 f.publicCloses.series.eth.symbol='btc:PriceUSD';assert.equal(normalize(f,before).cryptoSupplement.status,'not_connected');
});

test('private exact S&P and Nasdaq index histories are dated, do not accept index proxies or stale data',()=>{
 const f=fixtures(),closes=[{date:'2026-12-22',close:110},{date:'2026-12-21',close:100},{date:'2026-12-15',close:100},{date:'2026-11-22',close:100}];
 const common={scope:'private_personal_research',license:'FRED-personal-noncommercial-only',date_basis:'America/New_York',unit:'index_points',fetched_at:'2026-12-23T12:00:00Z',closes};
 f.publicCloses={schema:'public_daily_closes_v1',series:{spx:{...common,source:'S&P DJI via FRED',symbol:'SP500',meaning:'sp500_price_index_daily'},nq:{...common,source:'Nasdaq via FRED',symbol:'NASDAQ100',meaning:'nasdaq100_price_index_daily'}}};
 const now=Date.parse('2026-12-23T14:00:00Z'),m=normalize(f,now);
 for(const key of ['spx','nq']){assert.equal(row(m,key).status,'dated');assert.ok(row(m,key).returns.every(v=>Math.abs(v-10)<1e-8));}
 assert.equal(row(normalize(f,now+5*86400000),'nq').status,'stale');
 f.publicCloses.series.nq.symbol='QQQ';assert.equal(row(normalize(f,now),'nq').status,'not_connected');
 assert.equal(row(m,'equal').status,'not_connected');
});

test('private manually captured equal-weight sample is exact, sparse, and separately historical if a recent session is missing',()=>{
 const make=(closes)=>({source:'Servatmandi',source_url:'https://servatmandi.com/TsetmcIndex/Chart/67130298613737946',symbol:'67130298613737946',meaning:'tse_total_equal_weight_daily_index',unit:'index_points',scope:'private_personal_research',method:'manual_public_chart_sample',date_basis:'Asia/Tehran',fetched_at:'2026-12-24T15:00:52Z',closes});
 const now=Date.parse('2026-12-24T15:20:00Z'),f=fixtures();
 const closes=[{date:'2026-11-21',close:100},{date:'2026-12-14',close:100},{date:'2026-12-20',close:100},{date:'2026-12-21',close:110}];
 f.publicCloses={schema:'public_daily_closes_v1',series:{equal:make(closes)}};
 let e=row(normalize(f,now),'equal');
 assert.equal(e.status,'stale');assert.equal(e.observedDate,'2026-12-21');assert.equal(e.reason,'manual_index_missing_recent_session');
 assert.deepEqual(e.returns,[null,null,null]);assert.equal(e.aboveMa20,null);assert.equal(e.historicalSample.pointCount,4);
 assert.ok(e.historicalSample.returns.every(x=>Math.abs(x-10)<1e-8));
 const fresh=[{date:'2026-11-23',close:100},{date:'2026-12-16',close:100},{date:'2026-12-22',close:100},{date:'2026-12-23',close:110}];
 f.publicCloses.series.equal=make(fresh);
 e=row(normalize(f,now),'equal');assert.equal(e.status,'dated');assert.ok(e.returns.every(x=>Math.abs(x-10)<1e-8));assert.equal(e.aboveMa20,null);
 f.publicCloses.series.equal.closes=fresh.filter(r=>r.date!=='2026-12-22');
 assert.equal(row(normalize(f,now),'equal').returns[0],null);
 for(const alteration of [{symbol:'TEDPIX'},{scope:'public'},{method:'api'},{fetched_at:'2026-12-25T01:00:00Z'},{closes:[...fresh,fresh[0]]},{closes:[...fresh,{date:'2026-12-24',close:110}]},{closes:[...fresh,{date:'2026-12-18',close:110}]}]){
   f.publicCloses.series.equal={...make(fresh),...alteration};const invalid=row(normalize(f,now),'equal');assert.equal(invalid.status,'unverified');assert.ok(invalid.returns.every(x=>x===null));assert.equal(invalid.historicalSample,undefined);
 }
});
