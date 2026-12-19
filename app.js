/* Market Maker — frontend. Fetches the JSON files GitHub Actions regenerates
   twice daily (12:00 & 00:00 Tehran). Logic adapted from the macro-signal
   reference page (signal cards, gold/silver card, macro-extra cards). */
(function () {
  'use strict';

  var cards = document.querySelectorAll('.verdicts .card[data-key]');

  function fetchJSON(url) {
    return fetch(url + '?t=' + Date.now(), { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }

  var currentSignal = null;

  function paint(card, verdict, coverage, reason) {
    var unavailable = verdict === 'INSUFFICIENT_DATA';
    card.setAttribute('data-state', unavailable ? 'error' : verdict.toLowerCase());
    var label = card.querySelector('.verdict');
    label.textContent = unavailable ? 'داده کافی نیست' : verdict;
    label.lang = unavailable ? 'fa' : 'en';
    var badge = card.querySelector('.conf');
    badge.textContent = Number.isFinite(coverage)
      ? 'پوشش داده: ' + Math.round(coverage * 100) + '٪' : '';
    badge.lang = 'fa';
    var note = card.querySelector('.signal-note');
    note.textContent = reason || '';
  }

  function renderSignal() {
    var s = currentSignal;
    if (!s) return;
    var now = Date.now();
    cards.forEach(function (card) {
      var a = s[card.getAttribute('data-key')];
      if (s.schema_version !== 2 || !a) {
        paint(card, 'INSUFFICIENT_DATA', null, 'No freshness-checked snapshot');
        return;
      }
      var coverage = Number.isFinite(a.data_coverage) && a.data_coverage >= 0 && a.data_coverage <= 1
        ? a.data_coverage : null;
      var validUntil = Date.parse(a.valid_until || '');
      if (a.verdict === 'INSUFFICIENT_DATA') {
        paint(card, a.verdict, coverage, a.reason || 'Missing or stale inputs');
      } else if (['BUY', 'SELL', 'HOLD'].indexOf(a.verdict) === -1 ||
          coverage === null || !Number.isFinite(validUntil) || validUntil <= now) {
        paint(card, 'INSUFFICIENT_DATA', null, 'Snapshot expired or unverified');
      } else {
        paint(card, a.verdict, coverage, '');
      }
    });
  }

  function loadSignal() {
    fetchJSON('signal.json').then(function (s) {
      currentSignal = s;
      document.getElementById('stamp').textContent = s.generated_at_display || '';
      var age = s.generated_at || '';
      document.getElementById('age').textContent =
        'snapshot ' + age.replace('T', ' ').slice(0, 16);
      renderSignal();
    }).catch(function () {
      currentSignal = null;
      document.getElementById('stamp').textContent = 'Signal snapshot unavailable';
      document.getElementById('age').textContent = '';
      cards.forEach(function (card) {
        paint(card, 'INSUFFICIENT_DATA', null, 'Signal snapshot unavailable');
      });
    });
  }

  function loadGoldSilver() {
    fetchJSON('data/gold_silver.json').then(function (d) {
      var v = document.getElementById('gs-verdict');
      if (!d || !d.ratio) { v.textContent = '—'; return; }
      v.textContent = d.signal_fa || d.signal;
      document.getElementById('gs-conf').textContent = d.ratio.toFixed(2);
      document.getElementById('gs-meta').innerHTML =
        'طلا: ' + d.gold.last.toFixed(2) + ' USD  |  نقره: ' + d.silver.last.toFixed(2) + ' USD' +
        '<br>' + (d.advice || '');
      document.getElementById('gs-card').setAttribute('data-state', d.zone || 'neutral');
    }).catch(function () {
      document.getElementById('gs-verdict').textContent = 'OFFLINE';
      document.getElementById('gs-card').setAttribute('data-state', 'error');
    });
  }

  function loadGoldCopper() {
    fetchJSON('data/gold_copper.json').then(function (d) {
      var v = document.getElementById('gc-verdict');
      if (!d || !d.ratio) { v.textContent = '—'; return; }
      v.textContent = d.signal_fa || d.signal;
      document.getElementById('gc-conf').textContent = d.ratio.toFixed(1);
      var chg = (d.ratio_chg_20d_pct === null || d.ratio_chg_20d_pct === undefined)
        ? '—' : (d.ratio_chg_20d_pct > 0 ? '+' : '') + Number(d.ratio_chg_20d_pct).toFixed(1) + '%';
      document.getElementById('gc-meta').innerHTML =
        'طلا: ' + d.gold.last.toFixed(2) + ' USD  |  مس: ' + d.copper.last.toFixed(3) + ' USD' +
        '<br>تغییر ۲۰ روزه نسبت: ' + chg + ' — ' + (d.advice || '');
      document.getElementById('gc-card').setAttribute('data-state', d.zone || String(d.signal || 'hold').toLowerCase());
    }).catch(function () {
      document.getElementById('gc-verdict').textContent = 'OFFLINE';
      document.getElementById('gc-card').setAttribute('data-state', 'error');
    });
  }

  /* --- extra macro cards (Fear & Greed / BTC dominance / BTC ETF flow) --- */
  var MACRO_CARDS = [
    {
      id: 'fng-card', verdictId: 'fng-verdict', metaId: 'fng-meta', confId: 'fng-conf',
      read: function (d) {
        var f = d.fear_greed;
        if (!f || f.value === undefined || f.value === null) return null;
        var v = Number(f.value), verdict, state, note;
        if (v <= 45)      { verdict = 'BUY';  state = 'buy';  note = v <= 25 ? 'ترس شدید — فرصت خرید' : 'ترس — تدریجی خرید'; }
        else if (v <= 75) { verdict = 'HOLD'; state = 'hold'; note = v <= 55 ? 'خنثی — صبر کن' : 'طمع ملایم — احتیاط'; }
        else              { verdict = 'SELL'; state = 'sell'; note = 'طمع شدید — خطر اصلاح'; }
        return { verdict: verdict, state: state, value: String(v),
                 conf: f.classification || '', meta: (f.classification || '') + ' — ' + note };
      }
    },
    {
      id: 'dom-card', verdictId: 'dom-verdict', metaId: 'dom-meta', confId: 'dom-conf',
      read: function (d) {
        var x = d.btc_dominance;
        if (!x || x.btc_dominance_pct === undefined) return null;
        var v = Number(x.btc_dominance_pct), verdict, state, note;
        if (v < 50)       { verdict = 'BUY';  state = 'buy';  note = 'دومینیانس بیت‌کوین ضعیف — آلت‌کوین‌ها قوی‌تر'; }
        else if (v <= 60) { verdict = 'HOLD'; state = 'hold'; note = 'دومینیانس متعادل'; }
        else              { verdict = 'SELL'; state = 'sell'; note = 'دومینیانس بالا — پول روی بیت‌کوین متمرکز'; }
        return { verdict: verdict, state: state, value: v.toFixed(2) + '%', conf: '', meta: note };
      }
    },
    {
      id: 'etf-card', verdictId: 'etf-verdict', metaId: 'etf-meta', confId: 'etf-conf',
      read: function (d) {
        var e = d.etf_flow;
        if (!e || !e.daily_flows || !e.daily_flows.length) return null;
        var last = e.daily_flows[e.daily_flows.length - 1];
        var v = Number(last.net_flow_m);
        var recent = e.daily_flows.slice(-5), sum = 0, n = 0;
        recent.forEach(function (x) { sum += Number(x.net_flow_m); n++; });
        var avg5 = n ? sum / n : 0, verdict, state, note;
        if (avg5 > 100)        { verdict = 'BUY';  state = 'buy';  note = 'ورود پول قوی به ETF — تقاضای بیت‌کوین بالا'; }
        else if (avg5 > -100)  { verdict = 'HOLD'; state = 'hold'; note = 'جریان پول ETF خنثی'; }
        else                   { verdict = 'SELL'; state = 'sell'; note = 'خروج پول از ETF — ضعف تقاضا'; }
        return { verdict: verdict, state: state, value: (v > 0 ? '+' : '') + v.toFixed(0) + 'M',
                 conf: '5d avg ' + (avg5 > 0 ? '+' : '') + avg5.toFixed(0) + 'M',
                 meta: last.date + ' — ' + note };
      }
    }
  ];

  function paintMacro(card, r) {
    var el = document.getElementById(card.id);
    if (!el) return;
    el.setAttribute('data-state', r.state);
    document.getElementById(card.verdictId).textContent = r.verdict;
    document.getElementById(card.metaId).textContent = r.meta;
    var c = document.getElementById(card.confId);
    if (c) c.textContent = r.value + (r.conf ? ' · ' + r.conf : '');
  }

  function markOffline(card) {
    var el = document.getElementById(card.id);
    if (el) { el.setAttribute('data-state', 'error'); document.getElementById(card.verdictId).textContent = 'OFFLINE'; }
  }

  function loadMacroExtra() {
    fetchJSON('data/macro_extra.json').then(function (d) {
      MACRO_CARDS.forEach(function (card) {
        var r = card.read(d);
        if (!r) { markOffline(card); return; }
        paintMacro(card, r);
      });
    }).catch(function () { MACRO_CARDS.forEach(markOffline); });
  }

  /* --- countdown to the next 12:00 / 00:00 Tehran refresh --- */
  function tickNextUpdate() {
    var el = document.getElementById('next-update');
    if (!el) return;
    try {
      var parts = new Intl.DateTimeFormat('en-GB', {
        timeZone: 'Asia/Tehran', hour: '2-digit', minute: '2-digit', hour12: false
      }).formatToParts(new Date());
      var h = 0, m = 0;
      parts.forEach(function (p) {
        if (p.type === 'hour') h = parseInt(p.value, 10) % 24;
        if (p.type === 'minute') m = parseInt(p.value, 10);
      });
      var minsLeft = (h < 12 ? (12 - h) * 60 : (24 - h) * 60) - m;
      var hh = Math.floor(minsLeft / 60), mm = minsLeft % 60;
      el.textContent = 'next refresh in ' + hh + 'h ' + mm + 'm · Tehran time';
    } catch (e) { /* Intl unavailable — the static schedule chip still shows */ }
  }

  loadSignal();
  loadGoldSilver();
  loadGoldCopper();
  loadMacroExtra();
  tickNextUpdate();
  setInterval(loadSignal, 5 * 60 * 1000);
  setInterval(renderSignal, 15 * 1000);
  setInterval(loadGoldSilver, 5 * 60 * 1000);
  setInterval(loadGoldCopper, 5 * 60 * 1000);
  setInterval(loadMacroExtra, 5 * 60 * 1000);
  setInterval(tickNextUpdate, 60 * 1000);
})();
