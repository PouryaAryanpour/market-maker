/* Manually capture exactly one actual Tehran-date report bundle; no network, no backfill. */
'use strict';
const fs=require('node:fs'),path=require('node:path');
const adapter=require('./data-model'),rotationModel=require('./rotation-model'),reportModel=require('./report-model');
const ROOT=path.join(__dirname,'..'),OUT=path.join(__dirname,'reports.json');
function load(root=ROOT){
 const sources={global:'market_history.json',domestic:'iran_gold.json',tether:'data/usdt_daily.json',treasury:'data/treasury_yields.json',credit:'data/credit_stress.json',signal:'signal.json',wallexCloses:'dashboard-preview/wallex-closes.json',publicCloses:'dashboard-preview/public-closes.json',globalCloses:'dashboard-preview/global-closes.json',tgjuCloses:'dashboard-preview/tgju-closes.json'};
 return Object.fromEntries(Object.entries(sources).map(([k,p])=>{try{return[k,JSON.parse(fs.readFileSync(path.join(root,p),'utf8'))];}catch{return[k,null];}}));
}
function capture(input,now=Date.now()){
 const data=adapter.normalize(input,now),r=rotationModel.rotation(data.markets),d=rotationModel.decision(r,data.signal);
 return reportModel.buildReports(data,r,d);
}
function run(){
 const lock=OUT+'.lock',fd=fs.openSync(lock,'wx');
 try{
   const now=Date.now(),bundle=capture(load(),now);
   const existing=fs.existsSync(OUT)?JSON.parse(fs.readFileSync(OUT,'utf8')):{schema:reportModel.ARCHIVE,reports:[]};
   const result=reportModel.appendReport(existing,bundle,now);
   if(result.added){
     const temp=OUT+'.tmp';fs.writeFileSync(temp,JSON.stringify(result.archive,null,2)+'\n',{flag:'wx'});
     try{fs.renameSync(temp,OUT);}finally{if(fs.existsSync(temp))fs.unlinkSync(temp);}
   }
   console.log(JSON.stringify({added:result.added,reportDate:bundle.reportDate,generatedAt:bundle.generatedAt,daily:bundle.daily.available,weekly:bundle.weekly.available}));
 }finally{fs.closeSync(fd);fs.unlinkSync(lock);}
}
if(require.main===module)run();
module.exports={load,capture};
