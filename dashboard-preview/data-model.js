/* Stage 3: read-only display adapter. Does not calculate or change trading signals. */
'use strict';
(function(root, factory) {
  const model = factory();
  if (typeof module === 'object' && module.exports) module.exports = model;
  else root.MarketDashboardData = model;
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  const HOUR = 3600000, DAY = 24 * HOUR;
  const POLICY = Object.freeze({ dailyHours:96, dailyDays:4, walletHours:36, creditReviewDays:120 });
  const ASSETS = [ ['USDT/IRT','usdt'],['طلای ایران','gold18'],['شاخص هم‌وزن','equal'],['نقره جهانی','silver'],['XAUUSD','gold'],['WTI','oil'],['S&P 500','spx'],['NASDAQ','nq'],['BTCUSD','btc'] ];
  const SIGNAL_KEYS = ['asset_dollar','asset_gold','asset_coin','asset_meshgal','asset_gold18'];
  const finite = value => typeof value === 'number' && Number.isFinite(value);
  const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
  const positive = n => finite(n) && n > 0;
  function dayNumber(date) {
    if (typeof date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return null;
    const ms = Date.parse(date+'T00:00:00Z');
    return Number.isFinite(ms) && new Date(ms).toISOString().slice(0,10) === date ? ms/DAY : null;
  }
  function timestamp(value) {
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value) || dayNumber(value.slice(0,10))===null) return null;
    if (+value.slice(11,13)>23 || +value.slice(14,16)>59 || +value.slice(17,19)>59) return null;
    const ms = Date.parse(value); return Number.isFinite(ms) ? ms : null;
  }
  function zoneDate(ms, zone) {const parts = new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(ms)); const get=t=>parts.find(p=>p.type===t)?.value; return `${get('year')}-${get('month')}-${get('day')}`;}
  function base(source) {return {source, observedDate:null, observedAt:null, receivedAt:null, precision:null, status:'missing', reason:'source_missing'};}
  // Date-only precision stays date-only. Calendar ages use the named source timezone, never a fabricated observation time.
  function assessDate(record,date,receivedAt,now,zone,days) {
    const out={...record,precision:'date',observedDate:dayNumber(date)!==null?date:null,receivedAt:timestamp(receivedAt)!==null?receivedAt:null};
    const d=dayNumber(date), r=timestamp(receivedAt), today=dayNumber(zoneDate(now,zone));
    if(d===null || r===null || d>today || r>now || d>dayNumber(zoneDate(r,zone)))return {...out,status:'unverified',reason:'invalid_or_future_timestamp'};
    if(today-d>=days)return {...out,status:'stale',reason:'daily_age_limit'};
    return {...out,status:'dated',reason:null};
  }
  function assessTime(record,at,receivedAt,now,hours,precision='timestamp') {
    const obs=timestamp(at), received=timestamp(receivedAt); const out={...record,precision,observedAt:obs!==null?at:null,observedDate:obs!==null?zoneDate(obs,'Asia/Tehran'):null,receivedAt:received!==null?receivedAt:null};
    if(obs===null || received===null || obs>received || received>now)return {...out,status:'unverified',reason:'invalid_or_future_timestamp'};
    if(now-obs>=hours*HOUR)return {...out,status:'stale',reason:'observation_age_limit'};
    return {...out,status:'dated',reason:null};
  }
  function marketData(input, now) {
    const {global, domestic, tether}=input;
    return ASSETS.map(([label,key])=>{
      const record={...base(key==='gold18'?'TGJU':key==='usdt'?'Wallex':key==='equal'||key==='nq'?null:'TradingView'),key,label,returns:[null,null,null],aboveMa20:null};
      if(key==='equal'||key==='nq')return {...record,status:'not_connected',reason:'not_in_stage3'};
      if(key==='usdt') {
        if(!object(tether?.observations))return record;
        const last=Object.keys(tether.observations).sort().at(-1); if(!last)return record;
        const obs=tether.observations[last]; const meta=assessTime(record,obs?.observed_at,tether.updated_at,now,POLICY.walletHours,'trade_timestamp');
        if(tether.source!=='wallex_latest_trade'||tether.unit!=='toman_per_usdt'||!positive(obs?.price)||dayNumber(last)===null||last!==meta.observedDate)return {...meta,status:'unverified',reason:'invalid_trade_or_date'};
        return meta; // Four stored observations are not a 5/20/60-day archive.
      }
      const item=key==='gold18'?domestic?.instruments?.gold18:global?.series?.[key]; if(!object(item))return record;
      const meta=key==='gold18'?assessDate(record,item.last_date,domestic.fetched_at,now,'Asia/Tehran',POLICY.dailyDays):assessTime(record,item.bar_at,global.fetched_at,now,POLICY.dailyHours,'daily_bar_timestamp');
      if(!positive(item.last)||(key!=='gold18'&&global.source!=='tradingview'))return {...meta,status:'unverified',reason:'invalid_market_record'};
      if(meta.status!=='dated')return meta;
      return {...meta,returns:['chg_5d_pct','chg_20d_pct','chg_60d_pct'].map(k=>finite(item[k])?item[k]:null),aboveMa20:typeof item.above_ma20==='boolean'?item.above_ma20:null};
    });
  }
  function treasuryData(data,now) {const record={...base('US Treasury'),yields:null};if(!object(data))return record;const meta=assessDate(record,data.as_of,data.fetched_at,now,'America/New_York',POLICY.dailyDays);const yields=['3m','2y','5y','10y'].map(k=>data.yields?.[k]);if(data.source!=='us_treasury_par_yield_curve'||!yields.every(finite))return {...meta,status:'unverified',reason:'invalid_curve'};return meta.status==='dated'?{...meta,yields}:meta;}
  function creditData(data,now) {const record={...base('NY Fed'),verifiedOn:null,period:null,value:null};const metric=data?.metrics?.card_delinquency_flow;if(!object(metric))return record;const release=dayNumber(metric.release_date), verified=dayNumber(data.verified_on),today=dayNumber(zoneDate(now,'America/New_York'));const meta={...record,observedDate:release===null?null:metric.release_date,precision:'release_date',verifiedOn:verified===null?null:data.verified_on,period:typeof metric.period==='string'?metric.period:null};if(data.schema_version!==1||data.update_mode!=='manual_verified_quarterly'||release===null||verified===null||verified<release||verified>today||!finite(metric.value_pct)||metric.value_pct<0||metric.value_pct>100||!meta.period)return {...meta,status:'unverified',reason:'invalid_credit_release'};if(today-verified>=POLICY.creditReviewDays)return {...meta,status:'stale',reason:'credit_review_due'};return {...meta,status:'dated',value:metric.value_pct,reason:null};}
  function signalData(s,now) {
    const generated=timestamp(s?.generated_at); const base={generatedAt:generated!==null?s.generated_at:null,validCount:0,expiredCount:0,unavailableCount:SIGNAL_KEYS.length,earliestExpiry:null,nextExpiry:null,status:'unverified'};
    if(!object(s)||s.schema_version!==2||generated===null||generated>now)return base;
    const counts={validCount:0,expiredCount:0,unavailableCount:0};const expiries=[];
    for(const key of SIGNAL_KEYS) {const a=s[key];const at=timestamp(a?.valid_until);if(!['BUY','SELL','HOLD'].includes(a?.verdict)||!finite(a?.data_coverage)||a.data_coverage<0||a.data_coverage>1||at===null||at<=generated){counts.unavailableCount++;continue;}expiries.push(at);if(at<=now)counts.expiredCount++;else counts.validCount++;}
    const future=expiries.filter(at=>at>now);return {...base,...counts,earliestExpiry:expiries.length?new Date(Math.min(...expiries)).toISOString():null,nextExpiry:future.length?new Date(Math.min(...future)).toISOString():null,status:'checked'};
  }
  function normalize(input={},now=Date.now()) {if(!finite(now))throw new TypeError('Invalid check time');const markets=marketData(input,now),treasury=treasuryData(input.treasury,now),credit=creditData(input.credit,now),signal=signalData(input.signal,now);return {schema:'unified-dashboard-preview-v1',checkedAt:new Date(now).toISOString(),markets,treasury,credit,signal};}
  return {normalize,timestamp,dayNumber,POLICY,SIGNAL_KEYS};
});
