/* Gold/Copper ratio fetcher — macro cycle / reversal watcher.
   ratio = GC1! (COMEX gold futures) / HG1! (COMEX copper futures), closes aligned by date.
   (Both COMEX series share one trading calendar, so alignment is exact.)
   Rising ratio = safe-haven beating the growth metal (risk-off / recession pressure).
   Falling ratio = copper outperforming gold (growth expectations returning).

   Verdict (trend/reversal logic):
     ratio < MA20(ratio) and 20d change < -2%  -> BUY  (reversal start: risk-on returning)
     ratio > MA20(ratio) and 20d change > +2%  -> SELL (risk-off pressure building)
     otherwise                                 -> HOLD

   Usage: node fetch_gold_copper.js     -> writes data/gold_copper.json
*/
const TV = require('@mathieuc/tradingview');
const fs = require('fs');
const path = require('path');

const OUT = path.join(__dirname, 'data', 'gold_copper.json');

const PAIRS = [
  { key: 'gold',   symbol: 'COMEX:GC1!',   label: 'اونس طلا (COMEX)' },
  { key: 'copper', symbol: 'COMEX:HG1!',   label: 'مس جهانی (COMEX)' },
];

async function series(symbol) {
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const client = new TV.Client();
      const chart = new client.Session.Chart();
      chart.setMarket(symbol, { timeframe: 'D', range: 120 });
      await new Promise(r => setTimeout(r, 2200));
      const periods = chart.periods || [];
      const rows = periods
        .filter(p => typeof p.close === 'number' && p.time)
        .map(p => ({ time: p.time, close: p.close }));
      if (rows.length >= 60) return rows;
    } catch (e) { /* retry — TradingView occasionally drops the first frame */ }
  }
  return null;
}

function chgOf(closes, n) {
  return closes.length > n ? +(((closes[0] / closes[n] - 1) * 100).toFixed(3)) : null;
}
function avg(closes, n) {
  const w = closes.slice(0, n);
  return w.length ? w.reduce((a, b) => a + b, 0) / w.length : null;
}

(async () => {
  const out = { fetched_at: new Date().toISOString(), source: 'tradingview' };
  const byKey = {};
  for (const p of PAIRS) {
    const rows = await series(p.symbol);
    if (!rows) { console.error(`FAIL ${p.key}`); process.exit(1); }
    byKey[p.key] = rows;
    const closes = rows.map(r => r.close);
    out[p.key] = {
      last: closes[0],
      chg_5d_pct: chgOf(closes, 5),
      chg_20d_pct: chgOf(closes, 20),
      chg_60d_pct: chgOf(closes, 60),
      ma20: avg(closes, 20),
      ma50: avg(closes, 50),
      n: closes.length,
      symbol: p.symbol,
      label: p.label,
    };
    console.log(`  OK    ${p.key.padEnd(6)} ${p.symbol.padEnd(16)} last=${closes[0]}`);
  }

  // align daily closes by timestamp (newest first), then build the ratio series
  const copperByTime = new Map(byKey.copper.map(r => [r.time, r.close]));
  const ratios = [];
  for (const g of byKey.gold) {
    const c = copperByTime.get(g.time);
    if (c) ratios.push(g.close / c);
  }
  if (ratios.length < 60) { console.error('FAIL aligned ratio series too short'); process.exit(1); }

  const ratio = ratios[0];
  const ma20 = avg(ratios, 20);
  const ma50 = avg(ratios, 50);
  const chg20 = chgOf(ratios, 20);
  const sorted = [...ratios].sort((a, b) => a - b);
  const percentile120 = +((sorted.filter(v => v <= ratio).length / sorted.length) * 100).toFixed(1);

  out.ratio = +ratio.toFixed(2);
  out.ratio_chg_20d_pct = chg20;
  out.ratio_ma20 = ma20 !== null ? +ma20.toFixed(2) : null;
  out.ratio_ma50 = ma50 !== null ? +ma50.toFixed(2) : null;
  out.ratio_above_ma20 = ma20 !== null ? ratio > ma20 : null;
  out.ratio_percentile_120d = percentile120;
  out.n_aligned = ratios.length;

  if (ma20 !== null && chg20 !== null && ratio < ma20 && chg20 < -2) {
    out.signal = 'BUY';
    out.signal_fa = 'خرید';
    out.zone = 'buy';
    out.advice = 'نسبت طلا به مس در حال افت و زیر میانگین ۲۰ روزه است — مس از طلا جلو زده؛ نشونه آغاز وارونگی و برگشت ریسک‌پذیری';
  } else if (ma20 !== null && chg20 !== null && ratio > ma20 && chg20 > 2) {
    out.signal = 'SELL';
    out.signal_fa = 'فروش';
    out.zone = 'sell';
    out.advice = 'نسبت طلا به مس در حال رشد و بالای میانگین ۲۰ روزه است — فشار ریسک‌گریزی و رکودی در حال تشدید';
  } else {
    out.signal = 'HOLD';
    out.signal_fa = 'نگهداری';
    out.zone = 'hold';
    out.advice = 'نسبت طلا به مس حرکت روندداری ندارد — هنوز نشونه قطعی وارونگی دیده نمی‌شود';
  }

  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify(out, null, 2));
  console.log(`\nratio = ${out.ratio} (20d ${chg20}%, MA20 ${out.ratio_ma20}, pct120 ${percentile120})  ->  ${out.signal}`);
  console.log(`wrote ${OUT}`);
  process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
