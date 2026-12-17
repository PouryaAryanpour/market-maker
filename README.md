# Market Maker — مارکت میکر

**One verdict per asset: BUY, SELL or HOLD** — دلار، طلا، سکه امامی، مثقال و طلای ۱۸ عیار ایران، به‌علاوه نسبت طلا به نقره، شاخص ترس و طمع، دامیننس بیت‌کوین و جریان پول ETF بیت‌کوین.

ده کارت شیشه‌ای (frosted glass) روی یک صفحه، هر کارت فقط یک کلمه: **خرید، فروش یا نگهداری**.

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

## نحوه کار

```
TradingView / TGJU / Wallex / CNBC / Binance / RSS headlines
        → امتیاز نرمال‌شده [-1,+1] برای هر ورودی (signal_engine.py)
        → ترکیب وزن‌دار برای هر دارایی (وزن و جهت جداگانه برای هر دارایی)
        → BUY / SELL / HOLD + درصد اطمینان
```

- امتیاز کامپوزیت `≥ +0.16` → **BUY** · `≤ −0.16` → **SELL** · بین آن‌ها → **HOLD**
- اطمینان = سهم وزن ورودی‌هایی که دیتای زنده داشتند؛ اگر کمتر از `0.30` باشد، سیگنال اجباری **HOLD** می‌شود تا دیتای ناقص به‌جای سیگنال مطمئن جا زده نشود.
- هر منبع داده مستقل است و موتور در نبود هر منبع، با بقیه ورودی‌ها ادامه می‌دهد و ورودی‌های زنده را گزارش می‌کند.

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
│   └── macro_extra.json       # Fear & Greed / دامیننس / ETF Flow
├── signal_engine.py           # موتور وزن‌دهی و تولید سیگنال
├── fetch_market.js            # واکشی تاریخچه از TradingView
├── fetch_gold_silver.js       # نسبت طلا به نقره از TradingView
├── fetch_gold_copper.js       # نسبت طلا به مس (COMEX) — نشونه وارونگی
├── fetch_iran_gold.py         # واکشی ابزارهای طلای ایران از TGJU + ارزش ذوب و حباب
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
