'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const valid = value => typeof value === 'number' && Number.isFinite(value);
  const fmt = value => valid(value) ? `${value > 0 ? '+' : ''}${value.toFixed(2)}%` : '—';
  const page = document;
  const reasonLabel={completed_history_missing:'تاریخچهٔ پایانی در دسترس نیست',trade_snapshot_not_close:'ثبت معامله، نه قیمت پایانی',missing_yesterday_close:'پایان روز قبل موجود نیست',identity_not_verified:'شناسهٔ شاخص تأیید نشده',official_index_feed_unavailable:'تاریخچهٔ رسمی هم‌وزن در دسترس نیست',manual_index_missing_recent_session:'آخرین جلسهٔ مورد انتظار در نمونه نیست',invalid_manual_index_sample:'نمونهٔ دستی هم‌وزن نامعتبر است',index_history_permission_unverified:'تاریخچه یا اجازهٔ انتشار شاخص تأیید نشده',provider_rights_unverified:'مجوز منبع بیت‌کوین هنوز برای انتشار تأیید نشده',daily_age_limit:'داده قدیمی است',conflicting_history:'داده‌های متناقض',incomplete_or_mismatched_history:'تاریخچه ناقص یا ناسازگار'};
  const stateLabel = { dated:'ثبت تاریخ‌دار',stale:'قدیمی',unverified:'تأییدنشده',missing:'داده موجود نیست',not_connected:'هنوز متصل نیست' };
  const dateText = value => value ? new Intl.DateTimeFormat('fa-IR',{timeZone:'Asia/Tehran',dateStyle:'short',timeStyle:'short'}).format(new Date(value)) : '—';
  function cell(tr, value, cls, isHeader=false) { const td=page.createElement(isHeader?'th':'td'); if(isHeader)td.scope='row'; td.textContent=value; if(cls)td.className=cls; tr.append(td); return td; }
  async function get(url) { try { const r = await fetch(url,{cache:'no-store'}); if(!r.ok) return null; return await r.json(); } catch { return null; } }
  function recordMeta(rec) {
    const precision = rec.precision==='daily_bar_timestamp'?'زمان کندل (نه زمان بسته‌شدن قطعی)':rec.precision==='trade_timestamp'?'آخرین معامله در ثبت منبع':rec.precision==='release_date'?'تاریخ انتشار':'تاریخ منبع، بدون ساعت دقیق';
    return `منبع: ${rec.source??'—'} | ${precision}: ${rec.observedAt??rec.observedDate??'—'} | زمان دریافت: ${rec.receivedAt??'—'}${rec.sourceMethod?' | روش: '+rec.sourceMethod:''}${rec.reason?' | '+(reasonLabel[rec.reason]??'داده کافی نیست'):''}`;
  }
  function marketMap(markets) {
    const map=$('markets'); map.replaceChildren();
    for (const rec of markets) {
      const tr=page.createElement('tr'); cell(tr,rec.label,'row-label',true);
      const observation=rec.observedDate??'—'; const meta=cell(tr,'','market-meta'); meta.setAttribute('title',recordMeta(rec));meta.setAttribute('aria-label',recordMeta(rec)+' | '+stateLabel[rec.status]);
      const d=page.createElement('span');d.className='date';d.textContent=observation+(rec.source?' · '+rec.source:'');meta.append(d);
      const badge=page.createElement('span');badge.className=`freshness ${rec.status}`;badge.textContent=stateLabel[rec.status];meta.append(badge);
      for(const [i,v] of rec.returns.entries()) {const w=rec.returnWindows[i], horizon=[1,7,30][i];const adjusted=w&&w.actualDays!==horizon;const td=cell(tr,fmt(v)+(adjusted?'*':''),`num ${v===null?'missing':v>0?'pos':v<0?'neg':''}`);if(w){const detail=`${w.baseDate} → ${w.endDate} | ${w.actualDays} روز تقویمی | ${rec.source}`;td.setAttribute('title',detail);td.setAttribute('aria-label',fmt(v)+' | '+detail);}}
      const trend=rec.aboveMa20;cell(tr,trend===null?'—':trend?'بالاتر':'پایین‌تر',trend===null?'missing':'');map.append(tr);
    }
  }
  function svgEl(tag,attrs={},text) { const el=page.createElementNS('http://www.w3.org/2000/svg',tag); for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v); if(text!==undefined)el.textContent=text; return el; }
  function drawCurve(data) {
    const curve=$('curve'); curve.replaceChildren();
    const maturities=['3m','2y','5y','10y'];const ys=data.yields;
    $('treasury-date').textContent=`تاریخ: ${data.observedDate??'—'} · ${stateLabel[data.status]}`; $('treasury-date').setAttribute('title',recordMeta(data)); $('slope').textContent='10Y − 3M: —';
    if(data.status!=='dated'||!ys) {curve.setAttribute('aria-label','منحنی بازده اوراق؛ داده معتبر موجود نیست');curve.append(svgEl('text',{x:180,y:100,fill:'#a0aab9','text-anchor':'middle'},'داده معتبر موجود نیست'));return;}
    curve.setAttribute('aria-label',`Treasury ${data.observedDate}: ${maturities.map((k,i)=>k+' '+ys[i]+'%').join(', ')}`);
    const lo=Math.floor(Math.min(...ys)*4)/4-.25, hi=Math.ceil(Math.max(...ys)*4)/4+.25;
    const x=i=>54+i*91, y=v=>158-(v-lo)/(hi-lo)*130;
    for(let i=0;i<5;i++){const v=lo+(hi-lo)*i/4;const yy=y(v);curve.append(svgEl('line',{x1:42,y1:yy,x2:342,y2:yy,stroke:'#2b3542'}));curve.append(svgEl('text',{x:36,y:yy+4,'text-anchor':'end',fill:'#a0aab9','font-size':11,direction:'ltr'},v.toFixed(2)+'%'));}
    curve.append(svgEl('polyline',{points:ys.map((v,i)=>`${x(i)},${y(v)}`).join(' '),fill:'none',stroke:'#609cff','stroke-width':2.5}));
    ys.forEach((v,i)=>{curve.append(svgEl('circle',{cx:x(i),cy:y(v),r:4,fill:'#609cff',stroke:'#dbe9ff'}));curve.append(svgEl('text',{x:x(i),y:y(v)-9,fill:'#e5e9f0','text-anchor':'middle','font-size':12,direction:'ltr'},v.toFixed(2)));curve.append(svgEl('text',{x:x(i),y:180,fill:'#a0aab9','text-anchor':'middle','font-size':12,direction:'ltr'},maturities[i].toUpperCase()));});
    $('slope').textContent=`10Y − 3M: ${Math.round((ys[3]-ys[0])*100)} bp`;
  }
  const rotationReasons={member_unavailable:'یکی از اعضای گروه دادهٔ معتبر ندارد',window_missing:'بازهٔ مورد نیاز ناقص است',non_exact_window:'طول بازهٔ دقیق یکسان نیست',different_dates:'تاریخ شروع یا پایان یکسان نیست'};
  const names=rows=>rows.map(r=>r.label).join('، ');
  function rotationMap(result){
    const map=$('rotation');map.replaceChildren();const summary=$('rotation-summary');summary.replaceChildren();
    for(const g of result.groups){
      const header=page.createElement('tr');header.className='rotation-group';
      const th=cell(header,g.label+' ('+g.currency+')','row-label',true);th.setAttribute('colspan','4');map.append(header);
      for(const member of g.members){
        const tr=page.createElement('tr');cell(tr,member.label,'row-label',true);
        for(const w of g.windows){
          const rank=w.ranking.find(r=>r.key===member.key);
          const td=cell(tr,rank?`#${rank.rank} · ${fmt(rank.value)}`:'—',`num ${rank?(rank.value>0?'pos':rank.value<0?'neg':''):'missing'}`);
          const detail=rank?`${g.currency} | ${w.baseDate} → ${w.endDate} | رتبه ${rank.rank} | ${rank.source}`:`${g.currency} · ${w.days} روز: ${rotationReasons[w.reason]??'داده کافی نیست'}`;
          td.setAttribute('title',detail);td.setAttribute('aria-label',detail+(rank?' | '+fmt(rank.value):''));
        }
        map.append(tr);
      }
      const line=page.createElement('p');const unavailable=g.windows.filter(w=>w.status!=='comparable');
      line.textContent=g.currency+': '+(unavailable.length?unavailable.map(w=>`${w.days} روز: ${rotationReasons[w.reason]}`).join('؛ '):'هر سه بازه قابل مقایسه است.');
      summary.append(line);
    }
  }
  function decisionDesk(d){
    const labels={research_only:'دادهٔ مقایسه‌ای معتبر',partial_data:'دادهٔ مقایسه‌ای ناقص',insufficient_data:'داده کافی نیست'};
    $('desk-status').textContent=labels[d.status];$('desk-status').className='banner '+(d.status==='research_only'?'desk-research':'warn');
    $('trade-assessment').textContent='ارزیابی نشده؛ نه سیگنال ورود، نه نتیجهٔ بدون معامله';
    const clues=$('weekly-clues');clues.replaceChildren();
    for(const g of d.weekly){
      const card=page.createElement('div');card.className='weekly-card';
      const title=page.createElement('strong');title.textContent=g.label+' · 7D';card.append(title);
      const desc=page.createElement('p');
      if(g.status==='research_only'){
        desc.textContent=g.spread===0?`قدرت قیمت برابر در دقت نمایش · ${g.endDate}`:`بیشترین: ${names(g.strongest)} (${fmt(g.strongest[0].value)}) | کمترین: ${names(g.weakest)} (${fmt(g.weakest[0].value)})`;
        const details=page.createElement('small');details.textContent=`${g.baseDate} → ${g.endDate} · فاصله ${g.spread.toFixed(2)} واحد درصد`;card.append(desc,details);
      }else{desc.textContent='داده کافی نیست: '+(rotationReasons[g.reason]??'بازهٔ مشترک موجود نیست');card.append(desc);}
      clues.append(card);
    }
  }
  let reportPeriod='daily', selectedReport='live', latestReport=null, savedReports=[];
  const reportRowStatus={stale:'قدیمی',unverified:'تأییدنشده',missing:'موجود نیست',not_connected:'متصل نیست',window_unavailable:'بازهٔ دقیق موجود نیست',dated:'داده کافی نیست'};
  function reportCard(title){
    const card=page.createElement('article');card.className='report-card';const h=page.createElement('h3');h.textContent=title;card.append(h);return card;
  }
  function reportLine(card,text,cls=''){
    const p=page.createElement('p');p.textContent=text;if(cls)p.className=cls;card.append(p);return p;
  }
  function reportMarketLine(card,r){
    const desc=r.status==='available'?`${r.label}: ${fmt(r.value)} · ${r.endDate}`:`${r.label}: ${reportRowStatus[r.status]??'داده کافی نیست'}${r.observedDate?' · '+r.observedDate:''}`;
    const line=reportLine(card,desc,r.status==='available'?(r.value>0?'pos':r.value<0?'neg':''):'muted');
    const detail=r.status==='available'?`${r.baseDate} → ${r.endDate} | ${r.source}`:`${r.source??'منبع تأیید نشده'} | ${r.observedDate??'—'}`;
    line.setAttribute('title',detail);line.setAttribute('aria-label',desc+' | '+detail);
  }
  function groupLine(card,g){
    const groupName=g.currency==='IRT'?'تومان':'دلار';
    if(g.status!=='comparable'){reportLine(card,'مقایسهٔ '+groupName+': '+(rotationReasons[g.reason]??'داده کافی نیست'),'muted');return;}
    const best=g.strongest.map(r=>r.label).join('، '),worst=g.weakest.map(r=>r.label).join('، ');
    reportLine(card,g.spread===0?'قدرت قیمت در دقت نمایش برابر است.':`گروه ${groupName} · بیشترین: ${best} | کمترین: ${worst}`,'report-clue');
    reportLine(card,`${g.baseDate} → ${g.endDate} · فاصله ${g.spread.toFixed(2)} واحد درصد`,'muted');
  }
  function sourceLinks(card,links){
    const row=page.createElement('p');row.className='report-links';
    for(const [label,url] of links){const a=page.createElement('a');a.textContent=label;a.setAttribute('href',url);a.setAttribute('target','_blank');a.setAttribute('rel','noopener noreferrer');row.append(a);}
    card.append(row);
  }
  function renderReports(){
    if(!latestReport)return;
    const bundle=selectedReport==='live'?latestReport:savedReports.find(r=>r.reportDate===selectedReport);
    if(!bundle)return;
    const sec=bundle[reportPeriod],body=$('report-content');body.replaceChildren();
    $('report-daily').setAttribute('aria-pressed',String(reportPeriod==='daily'));$('report-weekly').setAttribute('aria-pressed',String(reportPeriod==='weekly'));
    $('report-meta').textContent=(selectedReport==='live'?'از آخرین ثبت‌های ذخیره‌شده':'گزارش ذخیره‌شده، بدون تفسیر دوباره')+' · روز تهران: '+bundle.reportDate+' · زمان بررسی: '+dateText(bundle.generatedAt)+' · '+sec.available+' از '+sec.total+' بازده دقیق قابل استفاده';
    const iran=reportCard('ایران · بازار داخلی');for(const k of ['usdt','gold18','equal'])reportMarketLine(iran,sec.rows.find(r=>r.key===k));groupLine(iran,sec.groups[0]);sourceLinks(iran,[['Wallex','https://wallex.ir/'],['TGJU طلای ایران','https://www.tgju.org/profile/geram18/history']]);body.append(iran);
    const global=reportCard('بازارهای جهانی');for(const k of ['gold','silver','oil','btc','spx','nq'])reportMarketLine(global,sec.rows.find(r=>r.key===k));groupLine(global,sec.groups[1]);sourceLinks(global,[['طلا','https://www.tgju.org/profile/ons/history'],['نقره','https://www.tgju.org/profile/silver/history'],['EIA WTI','https://www.eia.gov/dnav/pet/hist/rwtcd.htm'],['Coin Metrics · CC BY-NC','https://github.com/coinmetrics/data/blob/master/LICENSE']]);body.append(global);
    const macro=reportCard('اقتصاد کلان · آمریکا'),t=bundle.macro.treasury,c=bundle.macro.credit;
    if(t.status==='available'){
      reportLine(macro,`خزانه‌داری · ${t.observedDate}`,'muted');
      reportLine(macro,`3M ${t.yields[0].toFixed(2)}% | 2Y ${t.yields[1].toFixed(2)}% | 5Y ${t.yields[2].toFixed(2)}% | 10Y ${t.yields[3].toFixed(2)}%`,'metric-line');
      reportLine(macro,`5Y–2Y: ${t.spread5y2y} bp | 10Y–2Y: ${t.spread10y2y} bp | 10Y–3M: ${t.spread10y3m} bp`,'metric-line');
      reportLine(macro,'تغییر روزانه/هفتگی منحنی: تاریخچه کافی نیست','muted');
    }else reportLine(macro,'منحنی بازده معتبر موجود نیست','muted');
    if(c.status==='available'){reportLine(macro,`فشار اعتباری: جریان دیرکرد ۹۰+ روز ${c.value.toFixed(2)}% · ${c.period}`);reportLine(macro,`NY Fed · انتشار ${c.observedDate}`,'muted');}
    else reportLine(macro,'فشار اعتباری: دادهٔ معتبر موجود نیست','muted');
    reportLine(macro,'ریسک رکود: ارزیابی کامل انجام نشده','muted');sourceLinks(macro,[['Treasury','https://home.treasury.gov/resource-center/data-chart-center/interest-rates'],['NY Fed','https://www.newyorkfed.org/microeconomics/hhdc']]);body.append(macro);
    const missing=sec.rows.filter(r=>r.status!=='available').map(r=>r.label+' ('+(reportRowStatus[r.status]??'ناقص')+')');
    $('report-gaps').textContent=missing.length?'بازده دقیق در این نسخه موجود نیست: '+missing.join('، '):'همه بازده‌های این بازه ثبت شده‌اند.';
  }
  function setupArchive(raw,now){
    savedReports=MarketDashboardReports.archiveEntries(raw,now);
    const select=$('report-select');select.replaceChildren();const ongoing=page.createElement('option');ongoing.value='live';ongoing.textContent='آخرین داده‌های ثبت‌شده';select.append(ongoing);
    for(const b of savedReports){const opt=page.createElement('option');opt.value=b.reportDate;opt.textContent='بایگانی · '+b.reportDate;select.append(opt);}
    select.value=selectedReport;
    $('archive-status').textContent=savedReports.length?`${savedReports.length} ثبت واقعی · آخرین: ${savedReports[0].reportDate} · زمان‌بندی هنوز فعال نشده`:'هنوز گزارش ذخیره‌شدهٔ معتبر موجود نیست';
  }
  $('report-daily').addEventListener('click',()=>{reportPeriod='daily';renderReports();});
  $('report-weekly').addEventListener('click',()=>{reportPeriod='weekly';renderReports();});
  $('report-select').addEventListener('change',()=>{selectedReport=$('report-select').value;renderReports();});
  let input=null,lastSignature=null;
  function render() {
    if(!input)return;
    const data=MarketDashboardData.normalize(input);
    const rotation=MarketDashboardRotation.rotation(data.markets),desk=MarketDashboardRotation.decision(rotation,data.signal);
    if(typeof setTimeout==='function')setTimeout(render,MarketDashboardRotation.nextFreshnessCheck(Date.now(),data.signal.nextExpiry));
    const signature=JSON.stringify([data.markets,data.cryptoSupplement,data.treasury,data.credit,data.signal]);if(signature===lastSignature)return;lastSignature=signature;
    marketMap(data.markets);drawCurve(data.treasury);rotationMap(rotation);decisionDesk(desk);
    latestReport=MarketDashboardReports.buildReports(data,rotation,desk);renderReports();
    const c=data.credit; $('credit').textContent=c.value!==null?`دیرکرد ۹۰+ روز، جریان سالانه‌شده: ${c.value.toFixed(2)}% (${c.period})`:`${stateLabel[c.status]}${c.period?' · '+c.period:''}`;
    $('credit').setAttribute('title',`انتشار: ${c.observedDate??'—'} | بررسی: ${c.verifiedOn??'—'}`);
    const sig=data.signal; $('snapshot').textContent='زمان تولید ثبت مدل: '+dateText(sig.generatedAt);
    $('signal-expiry').textContent='زودترین انقضای ثبت مدل: '+dateText(sig.earliestExpiry);
    $('signal-status').textContent=sig.status==='checked'?`${sig.validCount} معتبر زمانی از ۵ · ${sig.expiredCount} منقضی · ${sig.unavailableCount} ناکافی`:'ثبت مدل تأیید نشده';
    const eth=data.cryptoSupplement;
    $('eth-reference').textContent=eth.status==='dated'? 'ETH/USD ref. · '+eth.observedDate+' · 1D '+fmt(eth.returns[0])+' | 7D '+fmt(eth.returns[1])+' | 30D '+fmt(eth.returns[2])+' · دادهٔ تکمیلی، خارج از رتبه‌بندی و گزارش':'ETH/USD ref. · '+stateLabel[eth.status]+' · —';
    $('eth-reference').setAttribute('title',recordMeta(eth));
    const equal=data.markets.find(r=>r.key==='equal'),sample=equal.historicalSample;
    $('equal-sample').textContent=sample?'ثروتمندی · نمونهٔ دستی تاریخی و شخصی تا '+sample.observedDate+' · '+sample.pointCount+' نقطه · 1D '+fmt(sample.returns[0])+' | 7D '+fmt(sample.returns[1])+' | 30D '+fmt(sample.returns[2])+' · '+(equal.status==='stale'?'قدیمی؛ خارج از بازده جاری و گزارش':'به‌روزرسانی خودکار نشده'):'شاخص هم‌وزن: نمونهٔ شخصی ثبت نشده است.';
    $('equal-sample').setAttribute('title',recordMeta(equal));
    const complete=data.markets.filter(r=>r.status==='dated'&&r.returns.every(valid)).length;
    const partial=data.markets.filter(r=>r.status==='dated'&&r.returns.some(valid)&&!r.returns.every(valid)).length;
    $('brief-text').textContent=`نقشه بازار: ${complete} از ${data.markets.length} بازار با بازده کامل، ${partial} ناقص، ${data.markets.length-complete-partial} بدون بازده معتبر.`;
  }
  Promise.all([get('../market_history.json'),get('../iran_gold.json'),get('../data/usdt_daily.json'),get('../data/treasury_yields.json'),get('../data/credit_stress.json'),get('../signal.json'),get('wallex-closes.json'),get('public-closes.json'),get('global-closes.json'),get('tgju-closes.json'),get('reports.json')]).then(([global,domestic,tether,treasury,credit,signal,wallexCloses,publicCloses,globalCloses,tgjuCloses,reportArchive])=>{
    input={global,domestic,tether,treasury,credit,signal,wallexCloses,publicCloses,globalCloses,tgjuCloses};
    const check=MarketDashboardData.normalize(input);setupArchive(reportArchive,Date.parse(check.checkedAt));render();
    // render schedules the next local freshness check without a network request.
  });
})();
