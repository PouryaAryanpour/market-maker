'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const valid = value => typeof value === 'number' && Number.isFinite(value);
  const fmt = value => valid(value) ? `${value > 0 ? '+' : ''}${value.toFixed(2)}%` : '—';
  const page = document;
  const reasonLabel={completed_history_missing:'تاریخچهٔ پایانی در دسترس نیست',trade_snapshot_not_close:'ثبت معامله، نه قیمت پایانی',missing_yesterday_close:'پایان روز قبل موجود نیست',identity_not_verified:'شناسهٔ شاخص تأیید نشده',official_index_feed_unavailable:'تاریخچهٔ رسمی هم‌وزن در دسترس نیست',index_history_permission_unverified:'تاریخچه یا اجازهٔ انتشار شاخص تأیید نشده',daily_age_limit:'داده قدیمی است',conflicting_history:'داده‌های متناقض',incomplete_or_mismatched_history:'تاریخچه ناقص یا ناسازگار'};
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
  let input=null,lastSignature=null;
  function render() {
    if(!input)return;
    const data=MarketDashboardData.normalize(input);
    const rotation=MarketDashboardRotation.rotation(data.markets),desk=MarketDashboardRotation.decision(rotation,data.signal);
    if(typeof setTimeout==='function')setTimeout(render,MarketDashboardRotation.nextFreshnessCheck(Date.now(),data.signal.nextExpiry));
    const signature=JSON.stringify([data.markets,data.treasury,data.credit,data.signal]);if(signature===lastSignature)return;lastSignature=signature;
    marketMap(data.markets);drawCurve(data.treasury);rotationMap(rotation);decisionDesk(desk);
    const c=data.credit; $('credit').textContent=c.value!==null?`دیرکرد ۹۰+ روز، جریان سالانه‌شده: ${c.value.toFixed(2)}% (${c.period})`:`${stateLabel[c.status]}${c.period?' · '+c.period:''}`;
    $('credit').setAttribute('title',`انتشار: ${c.observedDate??'—'} | بررسی: ${c.verifiedOn??'—'}`);
    const sig=data.signal; $('snapshot').textContent='زمان تولید ثبت مدل: '+dateText(sig.generatedAt);
    $('signal-expiry').textContent='زودترین انقضای ثبت مدل: '+dateText(sig.earliestExpiry);
    $('signal-status').textContent=sig.status==='checked'?`${sig.validCount} معتبر زمانی از ۵ · ${sig.expiredCount} منقضی · ${sig.unavailableCount} ناکافی`:'ثبت مدل تأیید نشده';
    const complete=data.markets.filter(r=>r.status==='dated'&&r.returns.every(valid)).length;
    const partial=data.markets.filter(r=>r.status==='dated'&&r.returns.some(valid)&&!r.returns.every(valid)).length;
    $('brief-text').textContent=`نقشه بازار: ${complete} از ${data.markets.length} بازار با بازده کامل، ${partial} ناقص، ${data.markets.length-complete-partial} بدون بازده معتبر. گزارش تحلیلی هنوز فعال نیست.`;
  }
  Promise.all([get('../market_history.json'),get('../iran_gold.json'),get('../data/usdt_daily.json'),get('../data/treasury_yields.json'),get('../data/credit_stress.json'),get('../signal.json'),get('wallex-closes.json'),get('public-closes.json'),get('global-closes.json'),get('tgju-closes.json')]).then(([global,domestic,tether,treasury,credit,signal,wallexCloses,publicCloses,globalCloses,tgjuCloses])=>{
    input={global,domestic,tether,treasury,credit,signal,wallexCloses,publicCloses,globalCloses,tgjuCloses};render();
    // render schedules the next local freshness check without a network request.
  });
})();
