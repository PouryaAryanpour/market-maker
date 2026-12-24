/* Stage 4: read-only display adapter. Does not calculate or change trading signals. */
'use strict';
(function(root, factory) {
  const model = factory();
  if (typeof module === 'object' && module.exports) module.exports = model;
  else root.MarketDashboardData = model;
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  const HOUR = 3600000, DAY = 24 * HOUR;
  const POLICY = Object.freeze({ dailyHours:96, dailyDays:4, walletHours:36, creditReviewDays:120 });
  const ASSETS = [ ['USDT/IRT','usdt'],['طلای ایران','gold18'],['شاخص هم‌وزن','equal'],['نقره جهانی','silver'],['XAUUSD','gold'],['WTI spot','oil'],['S&P 500','spx'],['NASDAQ-100','nq'],['BTC/USD ref.','btc'] ];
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
  const HORIZONS=[1,7,30];
  // Each horizon is anchored at the row's last completed observation, not today's clock.
  // Never look forward. For markets with closures, at most 3 calendar days before
  // the target are allowed; record the actual base date and duration.
  function calendarReturns(rows, end, gap=0) {
    const empty={returns:[null,null,null],returnWindows:[null,null,null],aboveMa20:null};
    const endDay=dayNumber(end); if(endDay===null||!Array.isArray(rows)||rows.length>180)return empty;
    const points=new Map();
    for(const row of rows) {
      const d=dayNumber(row?.date);
      if(d===null||d>endDay||!positive(row?.close))return empty;
      if(points.has(d)&&points.get(d)!==row.close)return empty;
      points.set(d,row.close);
    }
    const last=points.get(endDay);
    if(!positive(last))return empty;
    const dates=[...points.keys()].sort((a,b)=>b-a);
    const windows=HORIZONS.map(n=>{
      const base=dates.find(d=>d<=endDay-n&&d>=endDay-n-gap);
      if(base===undefined)return null;
      const value=(last/points.get(base)-1)*100;
      return finite(value)?{value,baseDate:new Date(base*DAY).toISOString().slice(0,10),endDate:end,actualDays:endDay-base}:null;
    });
    const recent=dates.slice(0,20);
    const ma=recent.length===20&&endDay-recent.at(-1)<=40?recent.reduce((sum,d)=>sum+points.get(d),0)/20:null;
    return {returns:windows.map(w=>w?.value??null),returnWindows:windows,aboveMa20:ma===null?null:last>ma};
  }
  function archived(record,rows,received,now,zone,gap,expectedEnd=null) {
    if(!Array.isArray(rows)||!rows.length)return {...record,reason:'completed_history_missing'};
    if(rows.length>180||rows.some(r=>dayNumber(r?.date)===null||!positive(r?.close)))return {...record,status:'unverified',reason:'invalid_history'};
    const end=rows.map(r=>r.date).sort().at(-1);
    const meta=assessDate(record,end,received,now,zone,POLICY.dailyDays);
    if((expectedEnd!==null&&end!==expectedEnd)||dayNumber(end)>=dayNumber(zoneDate(now,zone))||
      timestamp(received)===null||dayNumber(end)>=dayNumber(zoneDate(timestamp(received),zone)))return {...meta,status:'unverified',reason:'incomplete_or_mismatched_history'};
    const unique=new Map();for(const r of rows){if(unique.has(r.date)&&unique.get(r.date)!==r.close)return {...meta,status:'unverified',reason:'conflicting_history'};unique.set(r.date,r.close);}
    if(meta.status!=='dated')return meta;
    return {...meta,...calendarReturns(rows,end,gap)};
  }
  // ETH is supplementary research, not a tenth market in the frozen report/ILRM basket.
  function cryptoReference(publicCloses,key,now){
    const record={...base('Coin Metrics Community'),key,label:key.toUpperCase()+'/USD ref.',returns:[null,null,null],returnWindows:[null,null,null],aboveMa20:null};
    const item=publicCloses?.series?.[key];
    if(publicCloses?.schema!=='public_daily_closes_v1'||item?.source!=='Coin Metrics Community'||item?.symbol!==key+':PriceUSD'||item?.license!=='CC-BY-NC-4.0'||item?.date_basis!=='UTC')
      return {...record,status:'not_connected',reason:'provider_rights_unverified'};
    const result=archived({...record,sourceMethod:'daily UTC reference price'},item.closes,item.fetched_at,now,'UTC',0);
    if(result.status==='dated'&&dayNumber(zoneDate(now,'UTC'))-dayNumber(result.observedDate)>1)return {...result,status:'stale',reason:'missing_yesterday_close',returns:[null,null,null],returnWindows:[null,null,null],aboveMa20:null};
    return result;
  }
  function marketData(input, now) {
    const {global, domestic, tether, wallexCloses, publicCloses, globalCloses, tgjuCloses}=input;
    const tvSymbols={silver:'OANDA:XAGUSD',spx:'SP:SPX',nq:'NASDAQ:NDX'};
    return ASSETS.map(([label,key])=>{
      const source=key==='gold18'||key==='gold'?'TGJU':key==='usdt'?'Wallex':key==='equal'?null:key==='btc'?'Coin Metrics Community':key==='oil'?'EIA via FRED':'TradingView';
      const record={...base(source),key,label,returns:[null,null,null],returnWindows:[null,null,null],aboveMa20:null};
      if(key==='equal'){
        const item=publicCloses?.series?.equal;
        if(!item)return {...record,status:'not_connected',reason:'official_index_feed_unavailable'};
        const zone='Asia/Tehran';
        if(publicCloses.schema!=='public_daily_closes_v1'||item.source!=='Servatmandi'||item.symbol!=='67130298613737946'||
          item.meaning!=='tse_total_equal_weight_daily_index'||item.unit!=='index_points'||item.date_basis!==zone||
          item.scope!=='private_personal_research'||item.method!=='manual_public_chart_sample'||
          item.source_url!=='https://servatmandi.com/TsetmcIndex/Chart/67130298613737946')
          return {...record,status:'unverified',reason:'invalid_manual_index_sample'};
        const marked={...record,source:item.source,sourceMethod:'ثبت دستی نمودار عمومی؛ نمونهٔ شخصی'};
        const rows=item.closes, receipt=timestamp(item.fetched_at);
        if(!Array.isArray(rows)||!rows.length||rows.length>90||receipt===null||receipt>now||
          rows.some(r=>dayNumber(r?.date)===null||!positive(r?.close)||
            [4,5].includes(new Date(r.date+'T00:00:00Z').getUTCDay())||r.date>=zoneDate(receipt,zone))||
          new Set(rows.map(r=>r.date)).size!==rows.length)
          return {...marked,status:'unverified',reason:'invalid_manual_index_sample'};
        const end=rows.map(r=>r.date).sort().at(-1);
        const meta=archived(marked,rows,item.fetched_at,now,zone,0,end);
        if(!['dated','stale'].includes(meta.status))return meta;
        const sample=calendarReturns(rows,end,0);
        // Missing sessions in a sparse chart sample are not necessarily holidays.
        // Conservatively require the most recent prior Sat-Wed session; do not
        // supply a moving average or claim an automated update.
        let expected=dayNumber(zoneDate(now,zone)) - 1;
        while([4,5].includes(new Date(expected*DAY).getUTCDay()))expected--;
        const fresh=meta.status==='dated'&&dayNumber(end)===expected;
        return {...meta,status:fresh?'dated':'stale',reason:fresh?null:'manual_index_missing_recent_session',
          returns:fresh?sample.returns:[null,null,null],returnWindows:fresh?sample.returnWindows:[null,null,null],
          aboveMa20:null,historicalSample:{observedDate:end,pointCount:rows.length,returns:sample.returns,returnWindows:sample.returnWindows}};
      }
      if(['gold18','gold','silver'].includes(key)){
        const specs={gold18:['geram18','toman_per_gram_18k'],gold:['ons','usd_per_ounce'],silver:['silver','usd_per_ounce']};
        const saved=tgjuCloses?.series?.[key],spec=specs[key];
        if(tgjuCloses?.source==='tgju_archive_close'&&tgjuCloses.date_basis==='Asia/Tehran'&&saved?.symbol===spec[0]&&saved.unit===spec[1]){
          const candidate=archived({...record,source:'TGJU',sourceMethod:saved.source_method??'archive_snapshot'},saved.closes,saved.fetched_at,now,'Asia/Tehran',3);
          const currentRows=domestic?.close_history?.[key==='gold18'?'gold18':'gold_oz'];
          const currentEnd=Array.isArray(currentRows)&&currentRows.length?currentRows.map(r=>r.date).sort().at(-1):null;
          if(key==='silver'||!currentEnd||candidate.observedDate>currentEnd)return candidate;
        }
      }
      if(key==='gold'||key==='gold18'){
        const rows=domestic?.close_history?.[key==='gold18'?'gold18':'gold_oz'];
        if(key==='gold18'){
          const item=domestic?.instruments?.gold18;
          if(!object(item))return record;
          const meta=assessDate(record,item.last_date,domestic.fetched_at,now,'Asia/Tehran',POLICY.dailyDays);
          if(!positive(item.last)||item.symbol!=='geram18'||item.price_field!=='close')return {...meta,status:'unverified',reason:'invalid_market_record'};
          if(!Array.isArray(rows)||!rows.length)return {...meta,reason:'completed_history_missing'};
          if(!rows.some(r=>r.date===item.last_date&&r.close===item.last))return {...meta,status:'unverified',reason:'mismatched_close'};
          return archived(record,rows,domestic.fetched_at,now,'Asia/Tehran',3,item.last_date);
        }
        return archived(record,rows,domestic?.fetched_at,now,'Asia/Tehran',3);
      }
      if(key==='usdt'){
        if(wallexCloses?.source==='wallex_udf_closing_minute'&&wallexCloses.symbol==='USDTTMN'&&wallexCloses.unit==='toman_per_usdt'&&wallexCloses.date_basis==='Asia/Tehran'&&dayNumber(wallexCloses.requested_end)!==null){
          const result=archived(record,wallexCloses.closes,wallexCloses.fetched_at,now,'Asia/Tehran',0,wallexCloses.requested_end);
          if(result.status==='dated'&&dayNumber(zoneDate(now,'Asia/Tehran'))-dayNumber(result.observedDate)>1)return {...result,status:'stale',reason:'missing_yesterday_close',returns:[null,null,null],returnWindows:[null,null,null],aboveMa20:null};
          return result;
        }
        if(!object(tether?.observations))return record;
        const last=Object.keys(tether.observations).sort().at(-1); if(!last)return record;
        const obs=tether.observations[last],meta=assessTime(record,obs?.observed_at,tether.updated_at,now,POLICY.walletHours,'trade_timestamp');
        if(tether.source!=='wallex_latest_trade'||tether.unit!=='toman_per_usdt'||!positive(obs?.price)||dayNumber(last)===null||last!==meta.observedDate)return {...meta,status:'unverified',reason:'invalid_trade_or_date'};
        return {...meta,reason:'trade_snapshot_not_close'};
      }
      if(key==='btc')return cryptoReference(publicCloses,key,now);
      if(key==='oil'){
        const item=publicCloses?.series?.[key],zone='America/New_York';
        const validSource=(item?.source==='EIA'&&item?.symbol==='RWTC')||(item?.source==='EIA via FRED'&&item?.symbol==='DCOILWTICO');
        if(publicCloses?.schema!=='public_daily_closes_v1'||!validSource||item?.date_basis!==zone)return record;
        return archived({...record,source:item.source,sourceMethod:item.source==='EIA'?'official_daily_json':null},item.closes,item.fetched_at,now,zone,3);
      }
      if(key==='spx'||key==='nq'){
        const spec=key==='spx'?['SP500','S&P DJI via FRED','sp500_price_index_daily']:['NASDAQ100','Nasdaq via FRED','nasdaq100_price_index_daily'];
        const item=publicCloses?.series?.[key];
        if(publicCloses?.schema==='public_daily_closes_v1'&&item?.source===spec[1]&&item.symbol===spec[0]&&item.meaning===spec[2]&&item.unit==='index_points'&&item.scope==='private_personal_research'&&item.license==='FRED-personal-noncommercial-only'&&item.date_basis==='America/New_York')
          return archived({...record,source:item.source,sourceMethod:'official FRED daily price index / personal research'},item.closes,item.fetched_at,now,'America/New_York',3);
        if(item!=null)return {...record,status:'not_connected',reason:'index_history_permission_unverified'};
      }
      const series=globalCloses?.series?.[key];
      if(key==='silver'&&globalCloses?.source==='tradingview_completed_daily'&&globalCloses.date_basis==='UTC bar start date'&&series?.symbol===tvSymbols[key]){
        const newest=timestamp(series.newest_bar_at), fetched=timestamp(series.fetched_at);
        if(newest===null||fetched===null||newest>fetched||!Array.isArray(series.closes)||series.closes.some(r=>timestamp(r.bar_at)===null||timestamp(r.bar_at)>=newest||r.bar_at.slice(0,10)!==r.date))return {...record,status:'unverified',reason:'invalid_bar_history'};
        return archived(record,series.closes,series.fetched_at,now,'UTC',3);
      }
      if(key==='nq')return {...record,status:'not_connected',reason:'index_history_permission_unverified'};
      const item=global?.series?.[key]; if(!object(item))return record;
      const meta=assessTime(record,item.bar_at,global.fetched_at,now,POLICY.dailyHours,'daily_bar_timestamp');
      if(!positive(item.last)||global.source!=='tradingview'||item.symbol!==tvSymbols[key])return {...meta,status:'unverified',reason:'invalid_market_record'};
      return {...meta,reason:key==='spx'?'index_history_permission_unverified':'completed_history_missing'};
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
  function normalize(input={},now=Date.now()) {if(!finite(now))throw new TypeError('Invalid check time');const markets=marketData(input,now),treasury=treasuryData(input.treasury,now),credit=creditData(input.credit,now),signal=signalData(input.signal,now);return {schema:'unified-dashboard-preview-v1',checkedAt:new Date(now).toISOString(),markets,cryptoSupplement:cryptoReference(input.publicCloses,'eth',now),treasury,credit,signal};}
  return {normalize,timestamp,dayNumber,calendarReturns,POLICY,SIGNAL_KEYS};
});
