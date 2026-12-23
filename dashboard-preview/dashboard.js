'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const valid = value => typeof value === 'number' && Number.isFinite(value);
  const fmt = value => valid(value) ? `${value > 0 ? '+' : ''}${value.toFixed(2)}%` : '—';
  const rows = [ ['USDT/IRT','usdt'],['طلای ایران','gold18'],['شاخص هم‌وزن','equal'],['نقره جهانی','silver'],['XAUUSD','gold'],['WTI','oil'],['S&P 500','spx'],['NASDAQ','nq'],['BTCUSD','btc'] ];
  const page = document;
  function cell(tr, value, cls, isHeader=false) { const td=page.createElement(isHeader?'th':'td'); if(isHeader)td.scope='row'; td.textContent=value; if(cls)td.className=cls; tr.append(td); return td; }
  function dated(s) {const date = s?.last_date ?? s?.bar_at ?? null; return typeof date==='string' && /^\d{4}-\d{2}-\d{2}/.test(date) ? date.slice(0,10) : null; }
  function safeSnapshot(doc, key) { const obj=doc?.[key]; return obj && typeof obj === 'object' ? obj : {}; }
  async function get(url) { try { const r = await fetch(url,{cache:'no-store'}); if(!r.ok) return null; return await r.json(); } catch { return null; } }
  function marketMap(global, domestic, tether) {
    const series=safeSnapshot(global,'series'), instruments=safeSnapshot(domestic,'instruments');
    const observations=safeSnapshot(tether,'observations');
    const last=Object.keys(observations).filter(k=>/^\d{4}-\d{2}-\d{2}$/.test(k)&&valid(observations[k]?.price)&&typeof observations[k]?.observed_at==='string').sort().at(-1);
    const map=$('markets'); map.replaceChildren();
    for (const [label,key] of rows) {
      const tr=page.createElement('tr'); cell(tr,label,'row-label',true);
      const item=key==='gold18' ? instruments.gold18 : series[key];
      const date=key==='usdt' ? last : dated(item);
      cell(tr,date??'—',date?'date':'missing');
      for(const field of ['chg_5d_pct','chg_20d_pct','chg_60d_pct']) {
        const v=date&&valid(item?.[field])?item[field]:null;
        cell(tr,fmt(v),`num ${v===null?'missing':v>0?'pos':v<0?'neg':''}`);
      }
      const trend=date&&typeof item?.above_ma20==='boolean' ? item.above_ma20 : null;
      cell(tr,trend===null?'—':trend?'بالاتر':'پایین‌تر',trend===null?'missing':''); map.append(tr);
    }
  }
  function svgEl(tag,attrs={},text) { const el=page.createElementNS('http://www.w3.org/2000/svg',tag); for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v); if(text!==undefined)el.textContent=text; return el; }
  function drawCurve(data) {
    const curve=$('curve'); curve.replaceChildren();
    const maturities=['3m','2y','5y','10y'];const ys=maturities.map(k=>data?.yields?.[k]);
    if(!/^\d{4}-\d{2}-\d{2}$/.test(data?.as_of??'')||!ys.every(valid)) {curve.append(svgEl('text',{x:180,y:100,fill:'#a0aab9','text-anchor':'middle'},'داده معتبر موجود نیست'));return;}
    $('treasury-date').textContent='تاریخ مشاهده: '+data.as_of;
    curve.setAttribute('aria-label',`Treasury ${data.as_of}: ${maturities.map((k,i)=>k+' '+ys[i]+'%').join(', ')}`);
    const lo=Math.floor(Math.min(...ys)*4)/4-.25, hi=Math.ceil(Math.max(...ys)*4)/4+.25;
    const x=i=>54+i*91, y=v=>158-(v-lo)/(hi-lo)*130;
    for(let i=0;i<5;i++){const v=lo+(hi-lo)*i/4;const yy=y(v);curve.append(svgEl('line',{x1:42,y1:yy,x2:342,y2:yy,stroke:'#2b3542'}));curve.append(svgEl('text',{x:36,y:yy+4,'text-anchor':'end',fill:'#a0aab9','font-size':11,direction:'ltr'},v.toFixed(2)+'%'));}
    curve.append(svgEl('polyline',{points:ys.map((v,i)=>`${x(i)},${y(v)}`).join(' '),fill:'none',stroke:'#609cff','stroke-width':2.5}));
    ys.forEach((v,i)=>{curve.append(svgEl('circle',{cx:x(i),cy:y(v),r:4,fill:'#609cff',stroke:'#dbe9ff'}));curve.append(svgEl('text',{x:x(i),y:y(v)-9,fill:'#e5e9f0','text-anchor':'middle','font-size':12,direction:'ltr'},v.toFixed(2)));curve.append(svgEl('text',{x:x(i),y:180,fill:'#a0aab9','text-anchor':'middle','font-size':12,direction:'ltr'},maturities[i].toUpperCase()));});
    $('slope').textContent=`10Y − 3M: ${Math.round((ys[3]-ys[0])*100)} bp`;
  }
  function rotationPlaceholder(){for(const asset of ['طلا','نفت','سهام آمریکا','سهام ایران','کریپتو']) {const tr=page.createElement('tr');cell(tr,asset);for(let i=0;i<3;i++)cell(tr,'—','num missing');$('rotation').append(tr);}}
  rotationPlaceholder();
  Promise.all([get('../market_history.json'),get('../iran_gold.json'),get('../data/usdt_daily.json'),get('../data/treasury_yields.json'),get('../data/credit_stress.json'),get('../signal.json')]).then(([global,domestic,tether,treasury,credit,signal])=>{
    marketMap(global,domestic,tether);drawCurve(treasury);
    const c=credit?.metrics?.card_delinquency_flow;
    if(valid(c?.value_pct)&&typeof c.period==='string')$('credit').textContent=`دیرکرد ۹۰+ روز، جریان سالانه‌شده: ${c.value_pct.toFixed(2)}% (${c.period})`;
    if(typeof signal?.generated_at==='string'&&Number.isFinite(Date.parse(signal.generated_at))) $('snapshot').textContent='ثبت مدل: '+new Intl.DateTimeFormat('fa-IR',{timeZone:'Asia/Tehran',dateStyle:'short',timeStyle:'short'}).format(new Date(signal.generated_at));
    else $('snapshot').textContent='زمان ثبت مدل نامشخص';
    if(!global&&!domestic&&!tether&&!treasury&&!credit&&!signal) $('brief-text').textContent='داده‌های ذخیره‌شده در دسترس نیستند؛ نقشه بازار و اقتصاد کلان خالی باقی می‌مانند.';
  });
})();
