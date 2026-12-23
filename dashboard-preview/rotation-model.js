/* Stage 5: price-relative research only; no order, flow inference or signal score. */
'use strict';
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports)module.exports=api;
  else root.MarketDashboardRotation=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  const HORIZONS=Object.freeze([1,7,30]);
  const GROUPS=Object.freeze([
    Object.freeze({id:'irt',currency:'IRT',label:'تومان ایران',keys:Object.freeze(['usdt','gold18'])}),
    Object.freeze({id:'usd',currency:'USD',label:'دلار آمریکا',keys:Object.freeze(['silver','gold','oil','btc'])})
  ]);
  const EXCLUDED=Object.freeze(['equal','spx','nq']);
  const DAY=86400000;
  const finite=n=>typeof n==='number'&&Number.isFinite(n);
  function dayNumber(d){
    if(typeof d!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(d))return null;
    const t=Date.parse(d+'T00:00:00Z');
    return Number.isFinite(t)&&new Date(t).toISOString().slice(0,10)===d?t/DAY:null;
  }
  // Match exactly the displayed rounding so two visually equal returns have the same rank.
  const rounded=n=>{const v=Number(n.toFixed(2));return Object.is(v,-0)?0:v;};
  function compare(members,index){
    const days=HORIZONS[index], blank={days,status:'insufficient_data',reason:null,baseDate:null,endDate:null,ranking:[]};
    if(members.some(m=>!m||m.status!=='dated'))return {...blank,reason:'member_unavailable'};
    const windows=members.map(m=>m.returnWindows?.[index]);
    if(windows.some((w,i)=>!w||!finite(w.value)||w.value!==members[i].returns?.[index]))return {...blank,reason:'window_missing'};
    if(windows.some((w,i)=>{
      const start=dayNumber(w.baseDate),end=dayNumber(w.endDate);
      return start===null||end===null||end-start!==days||w.actualDays!==days||w.endDate!==members[i].observedDate;
    }))return {...blank,reason:'non_exact_window'};
    const {baseDate,endDate}=windows[0];
    if(windows.some(w=>w.baseDate!==baseDate||w.endDate!==endDate))return {...blank,reason:'different_dates'};
    const ranked=members.map((m,i)=>({key:m.key,label:m.label,source:m.source,value:rounded(windows[i].value)})).sort((a,b)=>b.value-a.value||a.key.localeCompare(b.key));
    let rank=0,previous;
    for(const [i,row] of ranked.entries()){
      if(i===0||row.value!==previous)rank=i+1;
      row.rank=rank;previous=row.value;
    }
    return {days,status:'comparable',reason:null,baseDate,endDate,ranking:ranked};
  }
  function rotation(markets){
    const map=new Map();
    for(const m of Array.isArray(markets)?markets:[])if(m?.key){if(map.has(m.key))map.set(m.key,null);else map.set(m.key,m);}
    const groups=GROUPS.map(g=>{
      const members=g.keys.map(k=>map.get(k));
      return {...g,members:g.keys.map((k,i)=>({key:k,label:members[i]?.label??k,status:members[i]?.status??'missing'})),windows:HORIZONS.map((_,i)=>compare(members,i))};
    });
    return {kind:'relative_price_strength',flowEvidence:'unavailable',sameCloseTime:false,excluded:[...EXCLUDED],groups};
  }
  function decision(result,signal){
    const weekly=result.groups.map(group=>{
      const w=group.windows[1];
      if(w.status!=='comparable')return {currency:group.currency,label:group.label,status:'insufficient_data',reason:w.reason,baseDate:null,endDate:null,strongest:[],weakest:[],spread:null};
      const first=w.ranking[0].value,last=w.ranking.at(-1).value;
      return {currency:group.currency,label:group.label,status:'research_only',reason:null,baseDate:w.baseDate,endDate:w.endDate,
        strongest:w.ranking.filter(r=>r.value===first),weakest:w.ranking.filter(r=>r.value===last),spread:rounded(first-last)};
    });
    const ok=weekly.filter(g=>g.status==='research_only').length;
    // Without a validated execution evaluator, neither a neutral legacy record nor a missing
    // input may be interpreted as a verified NO_TRADE. This phase offers research context only.
    return {status:ok===0?'insufficient_data':ok===weekly.length?'research_only':'partial_data',
      tradeAssessment:'not_evaluated',entry:null,invalidation:null,risk:null,flowEvidence:'unavailable',
      weekly,legacyTimeValid:signal?.status==='checked'?signal.validCount:null};
  }
  // Same UTC/Tehran calendar boundaries as the archive collectors. Recheck
  // exactly on the next boundary or legacy expiry; never do an extra fetch.
  function nextFreshnessCheck(now,expiry){
    if(!finite(now))throw new TypeError('Invalid check time');
    const nextMidnight=offset=>(Math.floor((now+offset)/DAY)+1)*DAY-offset;
    const boundaries=[now+60000,nextMidnight(0),nextMidnight(3.5*3600000)];
    const stamp=Date.parse(expiry);
    if(finite(stamp)&&stamp>now)boundaries.push(stamp);
    return Math.max(1,Math.min(...boundaries)-now);
  }
  return {rotation,decision,HORIZONS,nextFreshnessCheck};
});
