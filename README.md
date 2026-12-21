# Market Maker — مارکت میکر

**One verdict per asset: BUY, SELL or HOLD** — دلار، طلا، سکه امامی، مثقال و طلای ۱۸ عیار ایران، به‌علاوه نسبت طلا به نقره، شاخص ترس و طمع، دامیننس بیت‌کوین و جریان پول ETF بیت‌کوین. چند کارت کانتکست (منحنی بازده رسمی آمریکا، تقویم اقتصاد کلان، زمینه بازار و استرس اعتبار خانوار) و یک سناریوی دستی نزدک هم بدون حکم روی صفحه هستند و در امتیازها دخالت ندارند.

ده کارت حکم‌دار شیشه‌ای (frosted glass) روی یک صفحه، هر کارت فقط یک کلمه: **خرید، فروش یا نگهداری** — به‌علاوه کارت‌های کانتکست و سناریوی دستی بدون حکم.

🔗 **Live:** https://pouryaaryanpour.github.io/market-maker/

## کارت‌ها

| کارت | خوانش سیگنال |
|---|---|
| Dollar / Tether | ترکیب واگرایی تتر، بازده 10 ساله آمریکا، DXY، نفت، VIX، روند سکه و تنش ژئوپلیتیک |
| Gold (global) | روند ۲۰ روزه و میانگین‌های متحرک اونس، DXY و بازده اوراق (معکوس) |
| Coin · Emami | روند سکه + مومنتوم حباب سکه نسبت به ارزش ذوب |
| Mesghal · مثقال | روند مثقال و طلای ۱۸ داخلی |
| Gold 18k · ایران | روند طلای ۱۸ داخلی + ارزش ذوب (اونس × دلار × عیار) |
| Gold / Silver Ratio | بالای ۷۰: فروش طلا / خرید نقره · زیر ۵۵: خرید طلا / فروش نقره · بین آن‌ها: نگهداری |
| Gold / Copper Ratio · نسبت طلا به مس | روندی/وارونگی: نسبت زیر میانگین ۲۰ روزه و در حال افت (‎>2%‎ در ۲۰ روز) = خرید (آغاز وارونگی به ریسک‌پذیری)؛ بالای میانگین و در حال رشد = فروش (فشار رکودی)؛ وگرنه نگهداری |
| Fear & Greed | ترس (≤45): خرید · طمع شدید (≥76): فروش |
| BTC Dominance | زیر ۵۰٪: خرید (فصل آلت‌کوین) · بالای ۶۰٪: فروش |
| BTC ETF Net Flow | میانگین ۵ روزه ورود پول: بالای +100M$ خرید · زیر ‎−100M$‎ فروش |
| U.S. Treasury curve | کانتکست رسمی بدون حکم: شیب 10Y−3M و 10Y−2Y از بازده‌های روزانه خزانه‌داری آمریکا |
| U.S. macro calendar | تقویم دستی رویدادهای منتخب آمریکا به وقت تهران، بدون سیگنال |
| Market context | تغییر ۵ روزه DXY/VIX/SPX/نفت از اسنپ‌شات TradingView، بدون حکم |
| NQ scenario | چک دستی سناریو روی قرارداد آتی نزدک (بدون فید زنده یا سفارش) |
| U.S. credit stress | کانتکست فصلی اعتبار خانوار آمریکا، بدون اسکور |

## نحوه کار

```
TradingView / TGJU / Wallex / CNBC / Binance / RSS headlines
        → امتیاز نرمال‌شده [-1,+1] برای هر ورودی (signal_engine.py)
        → ترکیب وزن‌دار برای هر دارایی (وزن و جهت جداگانه برای هر دارایی)
        → BUY / SELL / HOLD یا «داده کافی نیست» + پوشش داده
```

- امتیاز کامپوزیت `≥ +0.16` → **BUY** · `≤ −0.16` → **SELL** · بین آن‌ها → **HOLD**
- پوشش داده = سهم وزن ورودی‌های قابل استفاده نسبت به مجموع وزن‌ها؛ نه احتمال موفقیت.
- پنج کارت مرکب به ورودی اصلی نیاز دارند: واگرایی معتبر دلار/تتر، روند اونس، و روند همان دارایی برای سکه، مثقال و طلای ۱۸. اگر ورودی اصلی نامعتبر باشد یا پوشش زیر ۳۰٪ باشد، «داده کافی نیست» جایگزین حکم می‌شود. آستانهٔ امتیاز همان ±۰٫۱۶ است؛ علامت اثر بازده دقیقاً یک‌بار در جدول جهت‌ها اعمال می‌شود.
- تاریخ مشاهده با زمان اجرای اسکریپت یکی نیست. سقف عمر: سری روزانه ۹۶ ساعت (تخمین محافظه‌کارانه، نه تقویم معاملاتی)، CNBC با زمانِ معتبر ۳۶ ساعت، تیکر BTC پانزده دقیقه و خبر ۴۸ ساعت. TradingView زمان بار را ثبت می‌کند؛ آخرین بار ممکن است هنوز بسته نشده باشد. تازگی هر ورودی فقط هنگام تولید گزارش گیت می‌شود؛ اعتبار نمایش حکم حداکثر ۱۸ ساعت است و فقط انقضای ورودی‌های روزانه/نقل‌قولی/خبری (و سقف ۱۸ ساعت) می‌تواند آن را کوتاه‌تر کند. ورودی لحظه‌ای (تیکر BTC) حکم را دقایقی بعد منقضی نمی‌کند، ولی اگر هنگام تولید تازه نباشد وارد امتیاز هم نمی‌شود.
- wedge دلار/تتر روزانه و هم‌تاریخ است: `fetch_usdt_daily.py` در هر ران، آخرین معامله زمان‌دار والکس را زیر تاریخ تهرانِ همان معامله در `data/usdt_daily.json` ثبت می‌کند و موتور آن را با پایانی‌های تاریخ‌دار دلار آزاد TGJU در آخرین تاریخ مشترک (داخل سقف ۹۶ ساعت) مقایسه می‌کند. ساعت خام نرخ لحظه‌ای TGJU، بدون تاریخ معتبر، مشاهده محسوب نمی‌شود و وارد wedge نمی‌شود. سری والکس از اولین ران ثبت می‌شود؛ تا وقتی تاریخ مشترکی شکل نگرفته، کارت دلار «داده کافی نیست» می‌ماند.
- [آرشیو TGJU](https://www.tgju.org/profile/price_dollar_rl/history) به‌ترتیب بازگشایی، کمترین، بیشترین و پایانی است. برای روند داخلی فقط قیمت پایانیِ تاریخ‌های گذشته استفاده می‌شود، نه کمترین روز. فایل‌های قبلی بدون نشانگر قیمت پایانی وارد امتیاز نمی‌شوند.
- حباب نسبی سکه در دو تاریخ مشترک از قیمت پایانی خود سکه، دلار آزاد و اونس TGJU محاسبه می‌شود: آخرین تاریخ مشترک و ۲۰ جلسهٔ مشترک قبل. روزهای بی‌داده پر نمی‌شوند. ارزش ذوب سکه از وزن ۸٫۱۳۶ گرم و خلوص ۹۰۰ در هزار استفاده می‌کند. این مقایسه بر مبنای تاریخ روزانه است، نه قیمت‌های هم‌ثانیه.
- طلای ۱۸ و مثقال در یک امتیاز دوبار شمرده نمی‌شوند: کارت هرکدام روند خودش را دارد و کارت سکه فقط از طلای ۱۸ به‌عنوان عامل ثانویه استفاده می‌کند. وزن حذف‌شده به ورودی دیگری منتقل نشده است.
- این گام مخصوص پنج کارت مرکب است؛ کارت‌های مستقل کریپتو، نسبت فلزات، اوراق و سناریوی NQ تغییر نکرده‌اند. نسخهٔ قبلی `signal.json` با رابط جدید تا تولید اولین فایل نسخهٔ ۲، حکم نمایش نمی‌دهد.

## آپدیت — فقط GitHub Actions

سرور یا کرون لوکال وجود ندارد. ورک‌فلوی `.github/workflows/refresh.yml` روزی **دو بار** اجرا می‌شود:

| ساعت تهران | کرون UTC |
|---|---|
| **۱۲:۰۰ ظهر** | `30 8 * * *` |
| **۰۰:۰۰ شب** | `30 20 * * *` |

کرون گیت‌هاب به وقت UTC است (تهران ‎UTC+3:30‎ و بدون تغییر ساعت تابستانی)؛ شروع ران ممکن است چند دقیقه با تأخیر باشد. هر ران فایل‌های JSON را بازتولید و با یک کامیت خودکار ثبت می‌کند؛ GitHub Pages هم همان نسخه را سرو می‌کند. بالای صفحه شمارش معکوس تا آپدیت بعدی (به وقت تهران) نمایش داده می‌شود.

کلید `TWELVE_DATA_KEY` (اختیاری) را می‌توان به‌عنوان Repository Secret تعریف کرد؛ موتور منبع TwelveData را فقط از روی env/secret می‌خواند و در نبود آن از قول‌های CNBC استفاده می‌کند.

## ساختار فایل‌ها

```
market-maker/
├── index.html                 # صفحه استاتیک — نه کارت شیشه‌ای
├── style.css                  # تم شیشه‌ای (backdrop-blur) و حالت‌های BUY/SELL/HOLD
├── app.js                     # واکشی signal.json و data/*.json + شمارش معکوس آپدیت بعدی
├── signal.json                # خروجی موتور (توسط Actions تولید و کامیت می‌شود)
├── market_history.json        # تاریخچه TradingView
├── iran_gold.json             # تاریخچه TGJU (سکه/مثقال/طلای ۱۸)
├── data/
│   ├── gold_silver.json       # نسبت طلا به نقره
│   ├── gold_copper.json       # نسبت طلا به مس (وارونگی)
│   ├── usdt_daily.json        # مشاهده روزانه تتر والکس (تجمیع‌شده توسط Actions)
│   └── macro_extra.json       # Fear & Greed / دامیننس / ETF Flow
├── signal_engine.py           # موتور وزن‌دهی و تولید سیگنال
├── fetch_market.js            # واکشی تاریخچه از TradingView
├── fetch_gold_silver.js       # نسبت طلا به نقره از TradingView
├── fetch_gold_copper.js       # نسبت طلا به مس (COMEX) — نشونه وارونگی
├── fetch_iran_gold.py         # واکشی ابزارهای طلای ایران از TGJU + ارزش ذوب و حباب
├── fetch_usdt_daily.py        # ثبت مشاهده روزانه تتر والکس برای wedge هم‌تاریخ
├── fetch_macro_extra.py       # Fear & Greed، دامیننس بیت‌کوین و ETF Flow
└── .github/workflows/refresh.yml
```

منابع داده: TradingView (بدون کلید)، TGJU، Wallex، CNBC، Binance و RSS تیترهای BBC / Al Jazeera / Guardian برای اسکور تنش ژئوپلیتیک.

## اجرای لوکال

```bash
npm ci
node fetch_market.js
node fetch_gold_silver.js
node fetch_gold_copper.js
python3 fetch_iran_gold.py
python3 fetch_usdt_daily.py
python3 fetch_macro_extra.py
python3 signal_engine.py --print
python3 -m http.server 8000   # سپس http://localhost:8000
```

## سلب مسئولیت

یک اندیکاتور مکانیکی بر اساس داده‌های عمومی بازار و اخبار، با مجموعه قوانین ثابت — **توصیه مالی نیست** و بازار می‌تواند خلاف هر قانون مکانیکی حرکت کند.

### U.S. consumer credit stress (quarterly, context only)

The separate card reads `data/credit_stress.json`. Its initial manually verified release
contains NY Fed annualized flow of eligible credit-card balances newly 90+ days overdue
(Q3 versus the same quarter a year earlier), and the SLOOS net percentage tightening card
standards (October survey versus July; FRED indexes these surveys in Q4 and Q3 respectively,
while October generally describes Q3 conditions). These are different denominators and
comparison periods; do not average them or use them as a recession or trade score.
Release date and observation/survey periods are separate from verification date.
The initial snapshot is a current-release comparison, not a point-in-time historical database.
For future replay, append verified release vintages and use only values known at the replay time.
Refresh manually upon new releases; after 120 days from either release the card flags review.
No credentials, workflow, scoring or paper-gold rule changes.

### Treasury curve, macro calendar, market context and NQ scenario (context only)

None of these cards produces a BUY/SELL/HOLD verdict or feeds the composite
signal scores.

- **Treasury curve** (`treasury_curve.js`, `data/treasury_yields.json`):
  `fetch_treasury_yields.py` collects the official daily par yields for
  3M/2Y/5Y/10Y directly from the U.S. Treasury. The card shows the 10Y−3M
  and 10Y−2Y slopes in basis points and flags snapshots older than four
  calendar days (America/New_York) as stale. Decision (2026-12-19): the
  official snapshot stays context-only. The scored `us10y` input remains
  the CNBC daily change, because the Treasury file retains dated levels,
  not a change series — wiring levels into scoring would first need dated
  history accumulation plus a backtest of the change definition.
- **Macro calendar** (`macro_context.js`): a short, manually verified list
  of upcoming BLS/Fed releases with source links, rendered in Asia/Tehran
  time. To update it, replace the `events` array with verified future
  releases in UTC ISO format before the last entry passes; the card says
  so explicitly when the saved schedule is expired or within 14 days of
  running out. Times are release times, not signal inputs.
- **Market context** (`macro_context.js`): five-day percentage changes for
  DXY, VIX, S&P 500 and WTI from the latest `market_history.json` snapshot,
  with fetch time, stale (>96h) and incomplete-coverage labels. Display
  only — the same series also feed the composite inputs through
  `signal_engine.py`, but this card itself never scores anything.
- **NQ scenario** (`nq_scenario.js`): a manual, client-side checklist for
  one dated CME NQ contract. `assessNqScenario` validates the contract
  code, 0.25-point level increments, non-conflicting
  confirmation/invalidation levels, a completed quarter-hour candle less
  than 30 minutes old (device timezone), complete and fresh market
  context, and a known upcoming calendar event, then reports only whether
  the entered close reached confirmation or invalidation. No quotes are
  fetched, nothing is stored or sent, and it is not a trade signal or
  order. Unit tests: `test_nq_scenario.js` (`node --test test_*.js`).
