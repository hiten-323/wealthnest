# WealthNest Intraday v2 — System Design

> **Paper Trading Only · NSE Cash Equities · Zero Leverage · After-Cost Metrics Only**
> Simulated results are not real money. No strategy promises guaranteed profit or zero losing trades. `NO TRADE` is always a valid outcome.

---

## 1. Starting Point & Reusable Box Inventory

Before building from scratch under `/workspace/wealthnest-intraday-v2/`, we audited what already exists on the box:

| Asset | Path | Summary | Reusable? |
|---|---|---|---|
| 1-Minute Historical Archive | `/workspace/wealthnest-data/smartapi_1m/` | 16 symbols: `NIFTY 50` (Jan 2015–2 Dec 2026) and 15 liquid Nifty 50 equities (Oct 2016–2 Dec 2026); 15,178,613 rows (~178 MB gzipped CSV). | **Yes** — primary intraday price/volume dataset. |
| Backfill Script & Scrip Master | `/workspace/wealthnest-data/backfill_smartapi_1m.py`, `scrip_master.json` | SmartAPI 1m downloader & token map. | **Yes** (read-only reference; credentials never touched). |
| Prior Project Copy | `/workspace/wealthnest-export/` | Prior daily/intraday studies, cost schedule (`costs.py`), Deflated Sharpe (`stats.py`), NSE holiday calendar (`data/calendar/nse_cm_holidays.json`). | **Reference only** — formulas reused for continuity; repo untouched. |
| Spec Summary | `/workspace/wealthnest/spec_v2_summary.md` | Core non-negotiables: after-cost survival, point-in-time honesty, deterministic risk & sizing, no leverage/F&O. | **Yes** — governing specification. |

### Prior Trial History (Carried Forward into Multiple-Testing Count)
- **Prior trials:** **824** across earlier strategy families.
- **Prior families passed:** **0**.
- **Explicitly rejected ideas:** "Previous day's losers bounce" was tested and failed; not revisited.
- Every new rule tested in v2 increments the cumulative trial counter (`824 + N_new`) used in the Bailey–López de Prado Deflated Sharpe Ratio (DSR).

---

## 2. Factor Data Inventory (Free & Point-in-Time)

Collected via `src/collect_factors.py` into `/workspace/wealthnest-intraday-v2/data/` using zero-cost public endpoints (no paid APIs, no broker credentials):

| Dataset | Source | File | Coverage | Point-in-Time Rule |
|---|---|---|---|---|
| 1m OHLCV (15 equities + Nifty 50) | SmartAPI archive (on box) | `/workspace/wealthnest-data/smartapi_1m/*.csv.gz` | Equities: 2016-10-03 to 2026-12-02; Nifty 50: 2015-01-01 to 2026-12-02 | Entry signal at bar `t`, fill at bar `t+1` open + slippage. |
| Global & Macro Daily (`^INDIAVIX`, `^GSPC`, `^IXIC`, `BZ=F`, `INR=X`, `^TNX`, `^NSEI`) | Yahoo Finance v8 Chart API | `data/global_macro_daily.csv` | 2015-01-01 to 2026-12-23 (~2,936–3,117 rows/series) | For NSE session `D`, only closes strictly dated `< D` are visible (US closes ~01:30–02:30 IST before NSE 09:15 IST open). |
| NSE Corporate Announcements | NSE public API (`corporate-announcements`) | `data/nse_announcements.csv` | 29,460 filings across all 15 equities (Oct 2016–Dec 2026) | Uses exact exchange broadcast timestamp `an_dt` (to the second). Overnight window = `(prev_day 15:30 IST, day D 09:15 IST)`. |
| NSE Board Meetings | NSE public API (`corporate-board-meetings`) | `data/nse_board_meetings.csv` | 1,126 meetings across all 15 equities (2016–2026) | Uses `bm_timestamp` < `day D 09:15 IST` and `bm_date == D`. |
| NSE Corporate Actions | NSE public API (`corporates-corporateActions`) | `data/nse_corporate_actions.csv` | 252 actions (dividends, splits, bonuses) across 15 equities (2016–2026) | Ex-date `exDate` known in advance. |
| India Macro Calendar | Public parliamentary / ECI dates | `data/india_macro_calendar.csv` | 14 high-impact dates (Union Budgets & Lok Sabha counting days, 2017–2026) | Calendar dates known in advance. |
| Latest FII/DII Cash Flows | NSE public API (`fiidiiTradeReact`) | `data/nse_fiidii_latest.json` | Latest trading session only (e.g. 22-Dec-2026) | Used in daily paper runner; **not** faked for historical backtests. |

### Explicitly Unavailable Free Historical Series (Recorded Honestly)
- **Multi-year daily FII/DII cash flow archive:** NSE's free JSON endpoint `fiidiiTradeReact` returns only the latest trading day.
- **Historical NSE bulk & block deals archive:** `https://www.nseindia.com/api/historical/bulk-deals` returned HTTP 503 Service Unavailable.
- **Intraday news sentiment / social media firehose:** No free, point-in-time historical archive exists for Indian equities. Neither FII/DII history, bulk deals, nor social sentiment is fabricated or backfilled with lookahead.

---

## 3. Six-Role Indian Intraday Paper Desk Architecture

Adapted from the multi-role check-and-balance desk concept (strictly using its separation of concerns, with zero hype or profit guarantees):

1. **Scanner (`src/roles.py :: ScannerRole`)**
   - Scans the 15 liquid Nifty 50 equities on 1-minute bars.
   - Measures opening gaps, 15m/30m opening ranges, early volume surge vs 20-day rolling mean, intraday VWAP distance, time-of-day windows (09:30–11:30 morning, 13:30–14:30 afternoon), relative strength vs Nifty 50, and stocks rising while Nifty falls.
   - Outputs structured candidate signals; never sizes or approves orders.

2. **Events & News Analyst (`src/roles.py :: EventsAnalystRole`)**
   - Evaluates point-in-time catalysts known strictly before entry:
     - Overnight NSE corporate announcements (`an_dt` between prior 15:30 IST and 09:15 IST), classified into material categories (financial results, order wins, dividends/buybacks/bonuses/splits, M&A/press releases) vs routine filings (trading window closure, ESOP allotments, analyst meet intimations).
     - Scheduled NSE board meetings on day `D` (announced prior to `D 09:15 IST`).
     - India macro event days (Union Budget, General Election counting days — flagged as high-volatility caution).
     - Global overnight cues: prior US S&P 500 & Nasdaq returns, Brent crude shock (> +2.5%), USD/INR stress (> +0.3%), US 10Y yield move.

3. **Sentiment & Flows Analyst (`src/roles.py :: SentimentFlowsRole`)**
   - Evaluates market-wide risk appetite using point-in-time data:
     - Prior-day India VIX level (Calm < 15, Normal 15–20, Elevated 20–25, Stress > 25).
     - Intraday universe breadth: fraction of the 15 Nifty 50 stocks currently trading above their intraday VWAP (computed strictly up to bar `t`).
     - Latest FII/DII net cash flows (in the daily paper runner when live NSE feed is fetched; marked `UNAVAILABLE` in historical replay).

4. **Skeptic (`src/roles.py :: SkepticRole`)**
   - Adversarial auditor that vetoes any setup or strategy failing hard statistical or operational checks:
     - Point-in-time / lookahead audit (rejects any feature timestamped at or after entry).
     - Multiple-testing check: cumulative trials `824 + N_new` in Deflated Sharpe Ratio (DSR ≥ 0.95 required for promotion).
     - After-cost feasibility check: expected gross move to target must comfortably exceed round-trip friction (₹61.57 realistic / ₹43.87 zero-brokerage at ₹25,000).
     - Sample-size & walk-forward gate audit (≥ 30 holdout trades, holdout PF > 1.3, max DD ≥ −25%, ≥ 60% walk-forward windows positive).
     - **Critical rule:** Until at least one strategy passes the full validation gate, Skeptic marks all live/paper-promotion rules as `GATE_UNPASSED` and blocks unverified deployment.

5. **Risk Manager (`src/roles.py :: RiskManagerRole`)**
   - Deterministic, non-AI position sizing and hard guardrails:
     - Paper capital: **₹25,000.00**.
     - 100% cash-backed integer share quantity: `qty = floor(min(cash_available, risk_capped_notional) / (entry_price * (1 + buffer)))`. Zero leverage, zero MIS margin, zero F&O.
     - Hard daily loss limit: **1% / ₹250.00**. Stop-loss distance plus round-trip costs must not breach ₹250; once realised daily loss reaches −₹250, trading halts for the rest of the session.
     - Max 1 concurrent position (to keep ₹25,000 notional economic against fixed per-order brokerage).
     - Mandatory square-off by **15:15 IST** (no overnight carry).
     - No martingale, no averaging down, no loss-chasing.

6. **Chief (`src/roles.py :: ChiefRole`)**
   - Synthesizes independent verdicts from Scanner, Events/News, Sentiment/Flows, Skeptic, and Risk.
   - Emits a machine-readable JSON decision record per session/date.
   - Approves a simulated trade **only** when independent roles agree, Risk approves sizing, Skeptic finds no gate violation, and expected after-cost gain is positive. Otherwise outputs **`NO TRADE`** with explicit per-role reasons.

---

## 4. Cost Model (NSE Intraday Cash Equity, Same-Day Square-Off)

All backtests are scored **after all costs**. No DP charge applies because every position is squared off same-day by 15:15 IST.

| Component | Realistic Discount Broker (`primary`) | Zero-Brokerage Baseline (`comparison`) |
|---|---|---|
| Brokerage | 0.03% per order, capped at ₹20/order (₹7.50/side on ₹25k = ₹15.00 RT) | ₹0.00 |
| STT | 0.025% on sell side only (₹6.25 on ₹25k) | 0.025% on sell side only |
| NSE Transaction Charge | 0.0030699% per side (₹1.535 RT on ₹25k) | 0.0030699% per side |
| SEBI Turnover Fee | 0.0001% per side (₹0.05 RT on ₹25k) | 0.0001% per side |
| IPFT | 0.0000001% per side (~₹0.0005 RT) | 0.0000001% per side |
| Stamp Duty | 0.003% on buy side only (₹0.75 on ₹25k) | 0.003% on buy side only |
| GST | 18% on (Brokerage + NSE Txn + SEBI + IPFT) | 18% on (NSE Txn + SEBI + IPFT) |
| DP Charge | ₹0.00 (same-day exit) | ₹0.00 |
| Half-Spread + Slippage | 2 bps + 5 bps = 7 bps per side (14 bps RT = ₹35.00 on ₹25k) | 7 bps per side (14 bps RT = ₹35.00) |
| **Total Round Trip @ ₹25,000** | **₹61.57 (24.63 bps)** | **₹43.87 (17.55 bps)** |

---

## 5. Validation Gate (Unchanged)

A rule passes **only** if every single criterion is met on the **holdout period (2022-01-01 to 2026-12-02)** after realistic costs:
1. **Train / Holdout Split:** Train `2016-10-03 – 2021-12-31`, Holdout `2022-01-01 – 2026-12-02`.
2. **Holdout Profit Factor:** `> 1.30`.
3. **Holdout Max Drawdown:** no worse than `−25.0%` (i.e. `>= -0.25`).
4. **Holdout Trade Count:** `>= 30` closed trades.
5. **Walk-Forward Consistency:** `>= 60%` of 6-month walk-forward windows (across the full 2016–2026 span, and reported for holdout too) have positive net PnL.
6. **Deflated Sharpe Ratio (DSR):** `>= 0.95` accounting for cumulative trials `N = 824 + 10 = 834`.

---

## 6. Pre-Declared Rule Set (10 Trials: `824 -> 834`)

All 10 rules are pre-declared before running any backtest on 2022+ holdout data:
1. `R01_ORB15_VOL_VIX`: 15-min Opening Range Breakout + early volume surge (>1.5× 20d avg) + prior India VIX < 20 + Nifty intraday > 0.
2. `R02_ORB30_GLOBAL_TAILWIND`: 30-min ORB + prior US S&P 500 > +0.3% + price > intraday VWAP.
3. `R03_VWAP_PULLBACK_TREND`: Mid-morning (10:00–13:30) pullback to intraday VWAP in a stock up > +0.5% from open while Nifty > VWAP.
4. `R04_GAP_AND_GO_GLOBAL`: Opening gap up (+0.8% to +3.0%) holding 15m low + positive US close + no Brent oil shock (< +2.5%).
5. `R05_GAP_FADE_OVEREXTENDED`: Opening gap down (−1.5% to −4.0%) with no overnight adverse announcement + VWAP reclaim (09:45–11:30) + VIX < 22.
6. `R06_RS_DOWN_MARKET`: Relative strength on down-market days — Nifty down ≤ −0.4% from open, stock up ≥ +0.5%, above VWAP, making new intraday high.
7. `R07_POST_ANN_MOMENTUM`: Point-in-time overnight material NSE announcement (`an_dt` in prev 15:30 – today 09:15) + positive 15m opening momentum above VWAP.
8. `R08_BOARD_MEETING_DRIFT`: Scheduled NSE board meeting on day `D` (announced before `D 09:15`) + 15m ORB breakout above VWAP.
9. `R09_AFTERNOON_BREAKOUT_TOD`: Time-of-day afternoon breakout (13:30–14:30) above morning (09:15–13:29) high + above VWAP + Nifty positive.
10. `R10_DESK_CONFLUENCE_CHIEF`: Six-role composite requiring ≥ 3 independent role signals (Scanner ORB+RS, Events/Global tailwind, Sentiment calm VIX + positive universe breadth ≥ 60%, Risk ₹250 cap).


---

## Wider Universe & Pre-Declared Additional Rules (Added Before Wider Backtest)

### Wider Liquid Higher-Volatility Universe (15 Additional NSE Cash Equities)
Pre-declared prior to backtesting (all listed prior to Oct 2016, high average daily turnover, higher intraday beta/volatility than the 15 mega-caps):
`ADANIENT, ADANIPORTS, BANKBARODA, BEL, BHEL, CANBK, DLF, HINDALCO, INDUSINDBK, JINDALSTEL, JSWSTEEL, PFC, PNB, RECLTD, VEDL`.

Combined 30-stock universe = 15 original Nifty 50 mega-caps + 15 liquid higher-volatility NSE equities (+ `NIFTY 50` index reference), extended through `2026-12-23`.

### Pre-Declared Additional Rules (`R11`–`R14`)
All rules obey the same hard constraints: 100% cash-backed within ₹25,000, zero leverage/margin/F&O, ₹250 hard daily loss limit, mandatory 15:15 IST square-off, signal at minute `m` -> fill at `m+1` open + execution drag, unchanged validation gate.

- **`R11_HIGH_VOL_ORB15_WIDE_STOP`**: 15m ORB on active-expansion days (`(orb15_hi - orb15_lo) / o[0] >= 0.008`, `vol15_ratio >= 2.0`, `VIX < 22`, `Nifty > 0`, `c[m] > orb15_hi`, `c[m] > vwap[m]`, 09:30–11:00 IST). Stop = `max(orb15_lo, c[m] * 0.985)`, hold to 15:15 IST.
- **`R12_EVENT_GAP_ORB15_CONTINUATION`**: Point-in-time overnight material NSE announcement + positive opening gap (`+0.5% <= gap <= +5.0%`) + `vol15_ratio >= 1.5` + breakout above `orb15_hi` & VWAP (09:30–11:00 IST). Stop = `max(orb15_lo, c[m] * 0.985)`, hold to 15:15 IST.
- **`R13_OPENING_RANGE_EXPANSION_RS`**: High-beta relative-strength expansion breakout (`ret_open >= +1.5%`, `RS vs Nifty >= +1.0%`, `vol15_ratio >= 1.8`, `c[m] > running_high`, `c[m] > vwap[m]`, 09:45–11:30 IST). Stop = `c[m] * 0.985`, hold to 15:15 IST.
- **`R14_BOARD_MEETING_HIGH_VOL_ORB`**: Point-in-time board-meeting day (`bm_timestamp < 09:15 IST`) + `vol15_ratio >= 1.5` + `Nifty > -0.3%` + breakout above `orb15_hi` & VWAP (09:30–11:30 IST). Stop = `max(orb15_lo, c[m] * 0.985)`, hold to 15:15 IST.
