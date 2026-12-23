/* Independent preview-only daily-bar collector using the repo's existing source.
   Never publishes or modifies production data or strategy inputs. */
'use strict';
const fs=require('node:fs');
const path=require('node:path');
// Only the silver fallback is still relevant; do not capture unverified US index archives.
const SYMBOLS=Object.freeze({silver:'OANDA:XAGUSD'});
const OUT=path.join(__dirname,'global-closes.json');
function completedBars(periods,receivedAt) {
  const received=Date.parse(receivedAt);
  if(!Array.isArray(periods)||!Number.isFinite(received))throw Error('Invalid response');
  const map=new Map();
  for(const p of periods) {
    if(!Number.isInteger(p?.time)||p.time<=0||p.time*1000>received||!Number.isFinite(p.close)||p.close<=0)throw Error('Invalid daily bar');
    const prior=map.get(p.time); if(prior!==undefined&&prior!==p.close)throw Error('Conflicting bars');
    map.set(p.time,p.close);
  }
  const sorted=[...map].sort((a,b)=>a[0]-b[0]);
  // Newest bar may still be open. A following daily bar is evidence that the earlier bar ended.
  const newest=sorted.pop(); if(!newest||sorted.length<2)throw Error('Insufficient completed bars');
  const day=t=>new Date(t*1000).toISOString().slice(0,10);
  const dates=new Set();
  const closes=sorted.slice(-90).map(([time,close])=>{
    const date=day(time); if(dates.has(date))throw Error('Ambiguous UTC bar date'); dates.add(date);
    return {date,close,bar_at:new Date(time*1000).toISOString()};
  });
  if(dates.has(day(newest[0])))throw Error('Ambiguous newest bar date');
  return {newest_bar_at:new Date(newest[0]*1000).toISOString(),closes};
}
function fetchSeries(TV,symbol) {
  return new Promise((resolve,reject)=>{
    let client,chart,settled=false;
    const timer=setTimeout(()=>finish(Error('Source timeout')),12000);
    function finish(error,value) {if(settled)return;settled=true;clearTimeout(timer);try{chart?.delete();client?.end();}catch{};error?reject(error):resolve(value);}
    try {
      client=new TV.Client();client.onError(()=>finish(Error('Source connection error')));
      chart=new client.Session.Chart();chart.onError(()=>finish(Error('Chart error')));
      chart.onUpdate(()=>{if(chart.periods?.length>=35)finish(null,chart.periods.map(p=>({time:p.time,close:p.close})));});
      chart.setMarket(symbol,{timeframe:'D',range:90});
    } catch(e){finish(e);}
  });
}
async function main(){
  const TV=require('@mathieuc/tradingview');
  let series={};
  if(fs.existsSync(OUT)){const previous=JSON.parse(fs.readFileSync(OUT,'utf8'));if(previous.source==='tradingview_completed_daily')series=previous.series??{};}
  let successes=0;const errors={};
  for(const [key,symbol] of Object.entries(SYMBOLS)){
    try {const periods=await fetchSeries(TV,symbol);const fetched_at=new Date().toISOString();const data=completedBars(periods,fetched_at);if(series[key]?.closes?.at(-1)?.date>data.closes.at(-1).date)throw Error('Regressive history'); series[key]={symbol,fetched_at,...data};successes++;console.log(key,data.closes.length,data.closes.at(-1).date);}
    catch(e){errors[key]=String(e.message).slice(0,100);console.log(key,errors[key]);}
  }
  if(!successes)throw Error('No verified bars; previous snapshot retained');
  const tmp=OUT+'.tmp';fs.writeFileSync(tmp,JSON.stringify({source:'tradingview_completed_daily',date_basis:'UTC bar start date',series,errors},null,2)+'\n');fs.renameSync(tmp,OUT);
}
if(require.main===module)main().then(()=>process.exit(0),e=>{console.error(e.message);process.exit(1);});
module.exports={completedBars,SYMBOLS};
