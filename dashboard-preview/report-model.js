/* Stage 6: one daily and rolling weekly readout from the same validated dashboard data. */
'use strict';
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports)module.exports=api;
  else root.MarketDashboardReports=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  const SCHEMA='market-maker-report-v1',ARCHIVE='market-maker-report-archive-v1';
  const DAYS=[1,7],DAY=86400000;
  const finite=n=>typeof n==='number'&&Number.isFinite(n);
  const knownKeys=['usdt','gold18','equal','silver','gold','oil','spx','nq','btc'];
  const timestamp=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):null;
  const day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(Date.parse(v+'T00:00:00Z')).toISOString().slice(0,10)===v?Date.parse(v+'T00:00:00Z')/DAY:null;
  const tehranDate=ms=>{const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Tehran',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(ms));const get=t=>parts.find(p=>p.type===t)?.value;return `${get('year')}-${get('month')}-${get('day')}`;};
  const round=n=>{const v=Number(n.toFixed(2));return Object.is(v,-0)?0:v;};
  const text=(v,max=100)=>typeof v==='string'&&v.length>0&&v.length<=max;
  function marketRows(markets,index){
    const n=DAYS[index];
    return knownKeys.map(key=>{
      const m=markets.find(x=>x.key===key),w=m?.returnWindows?.[index];
      const b=day(w?.baseDate),e=day(w?.endDate);
      const valid=m?.status==='dated'&&w&&finite(w.value)&&w.value===m.returns?.[index]&&e!==null&&b!==null&&e-b===n&&w.actualDays===n&&w.endDate===m.observedDate;
      return {key,label:m?.label??key,source:m?.source??null,observedDate:m?.observedDate??null,
        status:valid?'available':m?.status==='dated'?'window_unavailable':m?.status??'missing',
        value:valid?round(w.value):null,baseDate:valid?w.baseDate:null,endDate:valid?w.endDate:null};
    });
  }
  function reportGroups(rotation,index){
    return rotation.groups.map(g=>{
      const w=g.windows[index],valid=w.status==='comparable'&&w.ranking.length===g.keys.length;
      const best=valid?w.ranking[0].value:null,worst=valid?w.ranking.at(-1).value:null;
      return {currency:g.currency,status:valid?'comparable':'insufficient_data',reason:valid?null:w.reason,
        baseDate:valid?w.baseDate:null,endDate:valid?w.endDate:null,
        strongest:valid?w.ranking.filter(r=>r.value===best).map(r=>({key:r.key,label:r.label,value:r.value})):[],
        weakest:valid?w.ranking.filter(r=>r.value===worst).map(r=>({key:r.key,label:r.label,value:r.value})):[],
        spread:valid?round(best-worst):null};
    });
  }
  function reportSection(data,rotation,index){
    const rows=marketRows(data.markets,index);
    return {days:DAYS[index],available:rows.filter(r=>r.status==='available').length,total:rows.length,rows,groups:reportGroups(rotation,index)};
  }
  function macro(data){
    const t=data.treasury,c=data.credit;
    const validCurve=t.status==='dated'&&Array.isArray(t.yields)&&t.yields.length===4&&t.yields.every(finite);
    const validCredit=c.status==='dated'&&finite(c.value)&&text(c.period)&&day(c.observedDate)!==null;
    const y=validCurve?t.yields:null;
    return {treasury:{status:validCurve?'available':t.status,observedDate:t.observedDate,source:'US Treasury',yields:y,
      spread5y2y:y?Math.round((y[2]-y[1])*100):null,spread10y2y:y?Math.round((y[3]-y[1])*100):null,spread10y3m:y?Math.round((y[3]-y[0])*100):null,
      changes:'not_available'},credit:{status:validCredit?'available':c.status,observedDate:c.observedDate,period:c.period,source:'NY Fed',value:validCredit?c.value:null}};
  }
  function buildReports(data,rotation,desk){
    const ms=timestamp(data.checkedAt);if(ms===null)throw new TypeError('Invalid report capture time');
    return {schema:SCHEMA,generatedAt:data.checkedAt,reportDate:tehranDate(ms),mode:'research_only',daily:reportSection(data,rotation,0),weekly:reportSection(data,rotation,1),macro:macro(data),
      tradeAssessment:desk.tradeAssessment,flowEvidence:'unavailable'};
  }
  // Archived content is an actual point-in-time capture, not refreshed or reinterpreted.
  // Validate source shape and identity, do not use untrusted HTML or URL content.
  function validSection(s,n){
    const statuses=['available','window_unavailable','stale','unverified','missing','not_connected','dated'];
    if(!s||s.days!==n||s.total!==knownKeys.length||!Array.isArray(s.rows)||s.rows.length!==knownKeys.length||!Array.isArray(s.groups)||s.groups.length!==2)return false;
    const keys=new Set();
    for(const r of s.rows){
      if(!r||r.source==='Coinbase Exchange'||!knownKeys.includes(r.key)||keys.has(r.key)||!text(r.label)||!(r.source===null||text(r.source))||!(r.observedDate===null||day(r.observedDate)!==null)||!statuses.includes(r.status))return false;
      keys.add(r.key);
      if(r.status==='available'){if(!finite(r.value)||day(r.baseDate)===null||day(r.endDate)===null||day(r.endDate)-day(r.baseDate)!==n||r.endDate!==r.observedDate)return false;}
      else if(r.value!==null||r.baseDate!==null||r.endDate!==null)return false;
    }
    if(s.available!==s.rows.filter(r=>r.status==='available').length)return false;
    const groupKeys={IRT:['usdt','gold18'],USD:['silver','gold','oil','btc']},seen=new Set();
    for(const g of s.groups){
      if(!g||!Object.hasOwn(groupKeys,g.currency)||seen.has(g.currency)||!['comparable','insufficient_data'].includes(g.status)||!Array.isArray(g.strongest)||!Array.isArray(g.weakest))return false;
      seen.add(g.currency);
      const members=groupKeys[g.currency].map(k=>s.rows.find(r=>r.key===k));
      if(g.status==='comparable'){
        if(day(g.baseDate)===null||day(g.endDate)===null||day(g.endDate)-day(g.baseDate)!==n||!finite(g.spread)||members.some(r=>r.status!=='available'||r.baseDate!==g.baseDate||r.endDate!==g.endDate))return false;
        const max=Math.max(...members.map(r=>r.value)),min=Math.min(...members.map(r=>r.value));
        if(g.reason!==null||g.spread!==round(max-min))return false;
        for(const [list,val] of [[g.strongest,max],[g.weakest,min]]){
          const expected=members.filter(r=>r.value===val);
          if(list.length!==expected.length||new Set(list.map(r=>r.key)).size!==list.length||list.some(r=>!expected.some(e=>e.key===r.key&&e.label===r.label&&e.value===r.value)))return false;
        }
      }else if(g.spread!==null||g.baseDate!==null||g.endDate!==null||g.strongest.length||g.weakest.length||!text(g.reason))return false;
    }
    return true;
  }
  function validBundle(bundle,now){
    if(!bundle||bundle.schema!==SCHEMA||bundle.mode!=='research_only'||bundle.tradeAssessment!=='not_evaluated'||bundle.flowEvidence!=='unavailable')return false;
    const ms=timestamp(bundle.generatedAt);
    if(ms===null||!finite(now)||ms>now||bundle.reportDate!==tehranDate(ms)||!validSection(bundle.daily,1)||!validSection(bundle.weekly,7))return false;
    const t=bundle.macro?.treasury,c=bundle.macro?.credit;
    if(!t||!c||t.source!=='US Treasury'||c.source!=='NY Fed'||t.changes!=='not_available'||!(t.observedDate===null||day(t.observedDate)!==null)||!(c.observedDate===null||day(c.observedDate)!==null)||!(c.period===null||text(c.period)))return false;
    if(t.status==='available'){
      if(!Array.isArray(t.yields)||t.yields.length!==4||!t.yields.every(finite)||day(t.observedDate)===null)return false;
      const y=t.yields;if(t.spread5y2y!==Math.round((y[2]-y[1])*100)||t.spread10y2y!==Math.round((y[3]-y[1])*100)||t.spread10y3m!==Math.round((y[3]-y[0])*100))return false;
    }else if(t.yields!==null||t.spread5y2y!==null||t.spread10y2y!==null||t.spread10y3m!==null)return false;
    return c.status==='available'?finite(c.value)&&c.value>=0&&c.value<=100&&text(c.period)&&day(c.observedDate)!==null:c.value===null;
  }
  function archiveEntries(archive,now){
    if(!archive||archive.schema!==ARCHIVE||!Array.isArray(archive.reports)||archive.reports.length>366)return [];
    const seen=new Set(),out=[];
    for(const r of archive.reports){
      if(!validBundle(r,now)||seen.has(r.reportDate))return [];
      seen.add(r.reportDate);out.push(r);
    }
    return out.sort((a,b)=>b.reportDate.localeCompare(a.reportDate));
  }
  function appendReport(archive,bundle,now){
    if(!validBundle(bundle,now)||bundle.reportDate!==tehranDate(now))throw new Error('Invalid or noncurrent report capture');
    const entries=archiveEntries(archive,now);
    if(!archive||archive.schema!==ARCHIVE||!Array.isArray(archive.reports)||entries.length!==archive.reports.length)throw new Error('Existing archive invalid; not overwritten');
    if(entries.some(r=>r.reportDate===bundle.reportDate))return {archive,added:false};
    if(entries.length>=366)throw new Error('Archive limit reached; explicit retention decision required');
    return {archive:{schema:ARCHIVE,reports:[...entries,bundle].sort((a,b)=>b.reportDate.localeCompare(a.reportDate))},added:true};
  }
  return {buildReports,validBundle,archiveEntries,appendReport,tehranDate,SCHEMA,ARCHIVE};
});
