/* Release gate: read-only audit. No network, writes, deployment or trading. */
'use strict';
const fs=require('node:fs'),path=require('node:path');
const adapter=require('./data-model'),rotationModel=require('./rotation-model'),reportModel=require('./report-model'),capture=require('./capture-report');
const rights=require('./source-rights.json');
const SLOTS=Object.freeze({midnight:'30 20 * * *',noon:'30 8 * * *'});
function schedulePlan(event,schedule,now){
  if(!Number.isFinite(now))throw new TypeError('Invalid time');
  if(event!=='schedule'||![SLOTS.midnight,SLOTS.noon].includes(schedule))return {refresh:false,capture:false,reason:'manual_or_unknown_slot'};
  // Planned archive after the 12:00 Tehran refresh, not on midnight refresh.
  // A delayed noon job must still be within its same Tehran afternoon slot.
  const local=new Date(now+3.5*3600000),minute=local.getUTCHours()*60+local.getUTCMinutes();
  const noonWindow=minute>=12*60&&minute<18*60,midnightWindow=minute<6*60;
  if(schedule===SLOTS.noon&&!noonWindow||schedule===SLOTS.midnight&&!midnightWindow)return {refresh:false,capture:false,reason:'late_or_wrong_slot'};
  return {refresh:true,capture:schedule===SLOTS.noon,reason:null};
}
// Audit the data actually shipped. Explicit mappings are only for legacy schemas
// without a source field; all source tags, including rejected/unrendered raw rows,
// still enter the audit. Unlabeled new payloads fail closed.
const ALIASES=Object.freeze({tradingview:'TradingView',tradingview_completed_daily:'TradingView',tgju_archive_close:'TGJU',wallex_latest_trade:'Wallex',wallex_udf_closing_minute:'Wallex',us_treasury_par_yield_curve:'US Treasury'});
const INPUTS=Object.freeze({global:null,domestic:'TGJU',tether:null,treasury:null,credit:'NY Fed',signal:'Legacy signal inputs',wallexCloses:null,publicCloses:null,globalCloses:null,tgjuCloses:null});
function shippedSources(input,archive,additionalPayloads={}){
  const found=new Set();
  const add=src=>found.add(typeof src==='string'&&src.trim()?(Object.hasOwn(ALIASES,src)?ALIASES[src]:src):'<unlabeled>');
  function scan(obj,archiveMode=false){
    if(!obj||typeof obj!=='object')return;
    if(Array.isArray(obj)){obj.forEach(v=>scan(v,archiveMode));return;}
    // An unavailable archive placeholder with neither an observed date nor data is
    // only a UI label, not a distributed quote. Raw source tags are never skipped.
    if((!archiveMode&&Object.hasOwn(obj,'source'))||(archiveMode&&(obj.observedDate!=null||obj.value!=null||obj.yields!=null||obj.status==='available')))add(obj.source);
    for(const [k,v] of Object.entries(obj))if(k!=='source')scan(v,archiveMode);
  }
  for(const [key,payload] of Object.entries(input??{})){
    if(payload==null)continue;
    if(!Object.hasOwn(INPUTS,key)){found.add('<unlabeled input:'+key+'>');scan(payload);continue;}
    const legacy=INPUTS[key];
    if(legacy)add(legacy);
    else if(key==='publicCloses'){
      if(!payload.series||typeof payload.series!=='object')add(null);
      else for(const row of Object.values(payload.series))add(row?.source);
    }else if(!Object.hasOwn(payload,'source'))add(null);
    if(key==='global'||key==='globalCloses'){
      if(payload.series?.spx!=null)add('SP500');
      if(payload.series?.nq!=null)add('NASDAQ100');
    }
    scan(payload);
  }
  scan(archive,true);
  // A separate Pages payload inspection must explicitly enumerate any data files
  // outside capture.load(). Unclassified extra payloads cannot be waived here.
  for(const [file,payload] of Object.entries(additionalPayloads??{})){
    if(!payload||!Array.isArray(payload.sources)||!payload.sources.length)found.add('<unlabeled file:'+file+'>');
    else payload.sources.forEach(add);
    scan(payload?.data);
  }
  return [...found].sort();
}
function preflight({input,archive,additionalPayloads={},policy=rights,checks={},now=Date.now()}){
  const data=adapter.normalize(input,now),rotation=rotationModel.rotation(data.markets),desk=rotationModel.decision(rotation,data.signal);
  const report=reportModel.buildReports(data,rotation,desk);
  const blockers=[];
  if(policy.schema!=='market-maker-source-rights-v1'||policy.public_release_approved!==true)blockers.push('explicit_publication_approval_missing');
  const sources=shippedSources(input,archive,additionalPayloads);
  for(const name of sources){
    const status=Object.hasOwn(policy.sources??{},name)?policy.sources[name].status:null;
    if(status==='personal_only'){blockers.push('personal_only_source_not_public:'+name);}
    else if(status==='noncommercial_only'){
      if(policy.noncommercial_use_confirmed!==true)blockers.push('noncommercial_scope_unconfirmed:'+name);
      if(policy.sources[name].public_noncommercial_display_approved!==true)blockers.push('noncommercial_public_scope_unverified:'+name);
    }else if(!['public_with_attribution','official_public','licensed_for_public_display'].includes(status))blockers.push('source_rights_unverified:'+name);
    if(['public_with_attribution','noncommercial_only'].includes(status)&&checks.attributionVerified!==true)blockers.push('attribution_not_verified:'+name);
  }
  if(!checks.payloadReviewed)blockers.push('candidate_payload_review_pending');
  if(input.publicCloses?.series?.btc?.source==='Coinbase Exchange')blockers.push('restricted_coinbase_source');
  if(report.daily.available!==9||report.weekly.available!==9)blockers.push('market_history_coverage_incomplete');
  if(!checks.reportCoverageParity)blockers.push('legacy_report_coverage_incomplete');
  if(!checks.browserVerified)blockers.push('graphical_browser_not_verified');
  if(!checks.scheduledCadenceVerified)blockers.push('refresh_cadence_not_verified');
  if(!checks.historyReview)blockers.push('historical_public_repo_review_pending');
  const entries=reportModel.archiveEntries(archive,now);
  if(!entries.length)blockers.push('public_archive_has_no_valid_capture');
  if(archive?.reports?.some(b=>b.daily?.rows?.some(r=>r.source==='Coinbase Exchange')||b.weekly?.rows?.some(r=>r.source==='Coinbase Exchange')))blockers.push('restricted_archive_source');
  return {schema:'market-maker-release-audit-v1',checkedAt:data.checkedAt,ready:blockers.length===0,blockers,coverage:{daily:report.daily.available,weekly:report.weekly.available,total:9},archiveRecords:entries.length,shippedSources:sources,sourceStatus:data.markets.map(r=>({key:r.key,source:r.source,status:r.status,date:r.observedDate})),tradeAssessment:desk.tradeAssessment};
}
if(require.main===module){
  const archive=JSON.parse(fs.readFileSync(path.join(__dirname,'reports.json'),'utf8'));
  const r=preflight({input:capture.load(),archive});
  console.log(JSON.stringify(r,null,2));
  if(process.argv.includes('--strict')&&!r.ready)process.exitCode=1;
}
module.exports={schedulePlan,preflight,shippedSources,SLOTS};
