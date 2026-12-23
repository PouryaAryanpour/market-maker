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
function preflight({input,archive,policy=rights,checks={},now=Date.now()}){
  const data=adapter.normalize(input,now),rotation=rotationModel.rotation(data.markets),desk=rotationModel.decision(rotation,data.signal);
  const report=reportModel.buildReports(data,rotation,desk);
  const blockers=[];
  if(policy.schema!=='market-maker-source-rights-v1'||policy.public_release_approved!==true)blockers.push('explicit_publication_approval_missing');
  const requiredSources=['TGJU','Wallex','TradingView','SP500','NASDAQ100','TSETMC','NY Fed','Coin Metrics Community'];
  for(const name of requiredSources){
    const status=policy.sources?.[name]?.status;
    if(status==='noncommercial_only'){if(policy.noncommercial_use_confirmed!==true)blockers.push('noncommercial_scope_unconfirmed:'+name);}
    else if(!['public_with_attribution','official_public','licensed_for_public_display'].includes(status))blockers.push('source_rights_unverified:'+name);
  }
  if(input.publicCloses?.series?.btc?.source==='Coinbase Exchange')blockers.push('restricted_coinbase_source');
  if(report.daily.available!==9||report.weekly.available!==9)blockers.push('market_history_coverage_incomplete');
  if(!checks.reportCoverageParity)blockers.push('legacy_report_coverage_incomplete');
  if(!checks.browserVerified)blockers.push('graphical_browser_not_verified');
  if(!checks.scheduledCadenceVerified)blockers.push('refresh_cadence_not_verified');
  if(!checks.historyReview)blockers.push('historical_public_repo_review_pending');
  const entries=reportModel.archiveEntries(archive,now);
  if(!entries.length)blockers.push('public_archive_has_no_valid_capture');
  if(archive?.reports?.some(b=>b.daily?.rows?.some(r=>r.source==='Coinbase Exchange')||b.weekly?.rows?.some(r=>r.source==='Coinbase Exchange')))blockers.push('restricted_archive_source');
  return {schema:'market-maker-release-audit-v1',checkedAt:data.checkedAt,ready:blockers.length===0,blockers,coverage:{daily:report.daily.available,weekly:report.weekly.available,total:9},archiveRecords:entries.length,sourceStatus:data.markets.map(r=>({key:r.key,source:r.source,status:r.status,date:r.observedDate})),tradeAssessment:desk.tradeAssessment};
}
if(require.main===module){
  const archive=JSON.parse(fs.readFileSync(path.join(__dirname,'reports.json'),'utf8'));
  const r=preflight({input:capture.load(),archive});
  console.log(JSON.stringify(r,null,2));
  if(process.argv.includes('--strict')&&!r.ready)process.exitCode=1;
}
module.exports={schedulePlan,preflight,SLOTS};
