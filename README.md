# Market Maker — مارکت میکر

**One verdict per asset: BUY, SELL or HOLD** — dollar/tether, global gold, Emami coin,
mesghal, 18k gold, plus the gold/silver ratio, Fear & Greed, BTC dominance and BTC ETF flow.
Nine frosted-glass cards, one word each. Inspired by
[`apluscancode/macro-signal`](https://github.com/apluscancode/macro-signal), redesigned with a
glassmorphism / bento-grid UI (21st.dev preview language, rebuilt — not copied source).

🔗 Live (after Pages is enabled): `https://<user>.github.io/market-maker/`

## How it works

```
TradingView / TGJU / Wallex / CNBC / Binance / RSS headlines
        → normalized scores [-1,+1] (signal_engine.py)
        → weighted blend per asset
        → BUY / SELL / HOLD + confidence
```

- `fetch_market.js` — TradingView history (gold, silver, DXY, WTI, Brent, VIX, SPX, BTC)
- `fetch_gold_silver.js` — gold/silver ratio (>70: sell gold/buy silver · <55: buy gold/sell silver)
- `fetch_iran_gold.py` — TGJU history for sekee / sekeb / geram18 / mesghal + melt-value premiums
- `fetch_macro_extra.py` — Fear & Greed, BTC dominance, BTC ETF flow
- `signal_engine.py` — the weighted engine; writes `signal.json`
- `index.html` / `style.css` / `app.js` — static frosted-glass page (GitHub Pages, no build step)

Confidence = fraction of total input weight that had live data. Below 0.30 the verdict is forced to HOLD.

## Refresh schedule — GitHub Actions only

The workflow (`.github/workflows/refresh.yml`) runs **twice a day**:

| Tehran time | UTC cron |
|---|---|
| 12:00 | `30 8 * * *` |
| 00:00 | `30 20 * * *` |

GitHub cron is UTC (Tehran = UTC+3:30, no DST); scheduled runs may be delayed a few minutes.
`TWELVE_DATA_KEY` is an optional repository secret — without it the engine falls back to CNBC quotes.

## Run locally

```bash
npm ci
node fetch_market.js
node fetch_gold_silver.js
python3 fetch_iran_gold.py
python3 fetch_macro_extra.py
python3 signal_engine.py --print
python3 -m http.server 8000   # open http://localhost:8000
```

## Disclaimer

Mechanical indicator, not financial advice.
