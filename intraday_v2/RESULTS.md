# WealthNest Intraday v2 — After-Cost Backtest Results (Simulated)

> **All results below are simulated paper backtests on historical 1-minute NSE data.**
> **Simulated gains or losses are not real money. No strategy passed the validation gate.**
> **Desk Status:** `NO TRADE` (0 rules passed; cumulative **0 of 862 trials** passed after the wider-universe stage — see sections 4–6).

---

## Run Configuration & Validation Gate

- **Universe:** 15 liquid Nifty 50 equities + `NIFTY 50` index (`/workspace/wealthnest-data/smartapi_1m/`, 15.18M 1m rows, 2,504 trading days).
- **Train Window:** `2016-10-03 to 2021-12-31`
- **Holdout Window:** `2022-01-01 to 2026-12-02` (fresh ₹25,000 reset at 2022-01-01; zero leakage from Train).
- **Paper Capital & Risk:** ₹25,000.00 starting cash, 100% cash-backed (no leverage, margin, MIS, or F&O), max 1 concurrent position, hard ₹250.00 (1%) daily loss limit, mandatory square-off at 15:15 IST.
- **Point-in-Time Execution:** Signal evaluated at minute `m`, filled at minute `m+1` open + execution drag. Stop checked before target on intrabar ties.
- **Primary Cost Model (`india_intraday_discount_broker`):** 0.03% brokerage capped at ₹20/order + 0.025% sell STT + NSE txn 0.0030699% + SEBI 0.0001% + IPFT + 0.003% buy stamp + 18% GST + 7 bps/side spread & slippage = **₹61.57 round trip (24.63 bps)** at ₹25,000 notional.
- **Zero-Brokerage Baseline (`india_intraday_zero_brokerage`):** Same statutory + 7 bps/side drag, ₹0 brokerage = **₹43.87 round trip (17.55 bps)** at ₹25,000 notional.
- **Validation Gate (Unchanged):** Holdout PF > 1.30 · Max DD ≥ −25.0% · Trades ≥ 30 · 6-Month Walk-Forward Positive ≥ 60% · Deflated Sharpe ≥ 0.95 at **`N = 834`** cumulative trials (824 prior + 10 new).

---

## 1. Holdout Results (2022-01-01 to 2026-12-02) — Realistic After-Cost (Primary Gate)

| Rule | Trades | Win Rate | Profit Factor | Net PnL (₹) | Max DD | WF Positive | Deflated Sharpe | Gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `R01_ORB15_VOL_VIX` | 469 | 38.6% | 0.76 | ₹-9815.09 | -45.4% | 20% (10w) | 0.000 | **FAIL** |
| `R02_ORB30_GLOBAL_TAILWIND` | 498 | 34.7% | 0.57 | ₹-16904.57 | -69.1% | 0% (10w) | 0.000 | **FAIL** |
| `R03_VWAP_PULLBACK_TREND` | 1225 | 33.8% | 0.43 | ₹-23410.25 | -94.0% | 0% (10w) | 0.000 | **FAIL** |
| `R04_GAP_AND_GO_GLOBAL` | 199 | 36.7% | 0.58 | ₹-8343.41 | -35.2% | 10% (10w) | 0.000 | **FAIL** |
| `R05_GAP_FADE_OVEREXTENDED` | 93 | 39.8% | 0.56 | ₹-4327.11 | -18.4% | 30% (10w) | 0.000 | **FAIL** |
| `R06_RS_DOWN_MARKET` | 219 | 32.4% | 0.47 | ₹-10426.99 | -41.7% | 10% (10w) | 0.000 | **FAIL** |
| `R07_POST_ANN_MOMENTUM` | 243 | 36.6% | 0.65 | ₹-8904.82 | -38.7% | 10% (10w) | 0.000 | **FAIL** |
| `R08_BOARD_MEETING_DRIFT` | 111 | 36.0% | 0.65 | ₹-4660.83 | -21.3% | 30% (10w) | 0.000 | **FAIL** |
| `R09_AFTERNOON_BREAKOUT_TOD` | 647 | 31.2% | 0.46 | ₹-17186.29 | -69.7% | 0% (10w) | 0.000 | **FAIL** |
| `R10_DESK_CONFLUENCE_CHIEF` | 443 | 33.9% | 0.51 | ₹-16305.52 | -66.4% | 0% (10w) | 0.000 | **FAIL** |

---

## 2. Train Results (2016-10-03 to 2021-12-31) — Realistic After-Cost

| Rule | Trades | Win Rate | Profit Factor | Net PnL (₹) | Max DD | WF Positive | Deflated Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|
| `R01_ORB15_VOL_VIX` | 398 | 36.9% | 0.90 | ₹-4463.29 | -33.1% | 36% (11w) | 0.000 |
| `R02_ORB30_GLOBAL_TAILWIND` | 543 | 31.7% | 0.63 | ₹-16900.05 | -69.5% | 9% (11w) | 0.000 |
| `R03_VWAP_PULLBACK_TREND` | 1448 | 32.5% | 0.46 | ₹-24331.79 | -97.4% | 0% (11w) | 0.000 |
| `R04_GAP_AND_GO_GLOBAL` | 298 | 34.2% | 0.88 | ₹-4478.34 | -31.9% | 36% (11w) | 0.000 |
| `R05_GAP_FADE_OVEREXTENDED` | 96 | 32.3% | 0.62 | ₹-4465.38 | -20.9% | 36% (11w) | 0.000 |
| `R06_RS_DOWN_MARKET` | 313 | 29.4% | 0.65 | ₹-10905.74 | -49.1% | 27% (11w) | 0.000 |
| `R07_POST_ANN_MOMENTUM` | 319 | 33.2% | 0.77 | ₹-9698.06 | -44.4% | 18% (11w) | 0.000 |
| `R08_BOARD_MEETING_DRIFT` | 131 | 29.0% | 0.73 | ₹-5215.41 | -30.6% | 27% (11w) | 0.000 |
| `R09_AFTERNOON_BREAKOUT_TOD` | 720 | 35.0% | 0.65 | ₹-15117.94 | -60.7% | 18% (11w) | 0.000 |
| `R10_DESK_CONFLUENCE_CHIEF` | 353 | 34.8% | 0.55 | ₹-14395.37 | -59.7% | 9% (11w) | 0.000 |

---

## 3. Sensitivity Check — Holdout (2022–2026) at Zero Brokerage (₹43.87 RT @ ₹25k)

Even if intraday brokerage were ₹0 (leaving only statutory taxes + 7 bps/side spread & slippage), **0 of 10 rules pass**:

| Rule | Trades | Win Rate | Profit Factor | Net PnL (₹) | Max DD | WF Positive | Deflated Sharpe | Gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `R01_ORB15_VOL_VIX` | 469 | 40.9% | 0.90 | ₹-4215.86 | -25.9% | 40% | 0.000 | **FAIL** |
| `R02_ORB30_GLOBAL_TAILWIND` | 498 | 38.1% | 0.67 | ₹-13463.18 | -56.3% | 0% | 0.000 | **FAIL** |
| `R03_VWAP_PULLBACK_TREND` | 1242 | 36.5% | 0.54 | ₹-21925.16 | -88.6% | 0% | 0.000 | **FAIL** |
| `R04_GAP_AND_GO_GLOBAL` | 199 | 39.2% | 0.69 | ₹-5847.96 | -26.0% | 20% | 0.000 | **FAIL** |
| `R05_GAP_FADE_OVEREXTENDED` | 93 | 41.9% | 0.68 | ₹-2920.57 | -12.9% | 30% | 0.000 | **FAIL** |
| `R06_RS_DOWN_MARKET` | 219 | 33.8% | 0.57 | ₹-8075.81 | -32.3% | 10% | 0.000 | **FAIL** |
| `R07_POST_ANN_MOMENTUM` | 243 | 38.7% | 0.76 | ₹-5933.38 | -27.9% | 20% | 0.000 | **FAIL** |
| `R08_BOARD_MEETING_DRIFT` | 111 | 38.7% | 0.75 | ₹-3121.85 | -17.3% | 30% | 0.000 | **FAIL** |
| `R09_AFTERNOON_BREAKOUT_TOD` | 648 | 36.1% | 0.59 | ₹-13440.86 | -56.0% | 10% | 0.000 | **FAIL** |
| `R10_DESK_CONFLUENCE_CHIEF` | 443 | 36.8% | 0.62 | ₹-13098.11 | -54.3% | 0% | 0.000 | **FAIL** |

---

## Key Diagnostic Takeaways (Skeptic Verdict)

1. **Zero rules passed — even at ₹0 brokerage.** Holdout after-cost Profit Factor ranged from **0.43 to 0.76** (realistic) and **0.54 to 0.90** (zero brokerage). None approached the 1.30 PF hurdle, 60% walk-forward hurdle, or 0.95 Deflated Sharpe hurdle.
2. **Intraday friction dominates large-cap 1m moves on ₹25,000 cash capital.** At 24.63 bps round-trip cost (17.55 bps without brokerage), a rule must generate > +25 bps average gross edge per trade just to break even. On ultra-liquid Nifty 50 stocks (RELIANCE, HDFCBANK, TCS, etc.), standard opening-range, VWAP pullback, gap, relative-strength, and post-announcement intraday breakouts are quickly arbitrated away within minutes.
3. **Strict ₹250 daily loss cap protects survival, not expectancy.** The risk engine prevented blowups on single sessions, yet negative expectancy per trade still compounded into −18% to −94% cumulative simulated drawdowns over 5 years.
4. **Operational Decision:** The Six-Role Desk's `Skeptic` and `Chief` roles therefore keep all strategies disabled (`NO TRADE`) until a distinct edge passes the unchanged gate.

---

## 4. Gross (Zero-Cost) Diagnostic — Original 15 Nifty 50 Mega-Caps (2016-10-03 to 2026-12-02)

Diagnostic only, **not a gate evaluation**: the same R01–R10 signals were re-simulated with zero costs and zero slippage to see whether any rule has an edge *before* costs. Source: `artifacts/gross_diagnostic_15.json`. No new trials are counted for this diagnostic (same 10 rules).

| Rule | Train Gross PF | Train After-cost PF | Holdout Gross PF | Holdout Gross avg/trade | Holdout After-cost PF | Holdout Gross PF on after-cost trades | Avg cost/trade (holdout) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `R01_ORB15_VOL_VIX` | 1.44 | 0.90 | 1.36 | ₹32.05 | 0.76 | 1.33 | ₹41.77 |
| `R02_ORB30_GLOBAL_TAILWIND` | 1.10 | 0.63 | 1.02 | ₹1.73 | 0.57 | 1.08 | ₹38.51 |
| `R03_VWAP_PULLBACK_TREND` | 0.97 | 0.46 | 0.97 | ₹-2.24 | 0.43 | 0.93 | ₹17.45 |
| `R04_GAP_AND_GO_GLOBAL` | 1.36 | 0.88 | 1.06 | ₹5.38 | 0.58 | 1.08 | ₹47.96 |
| `R05_GAP_FADE_OVEREXTENDED` | 1.09 | 0.62 | 1.07 | ₹6.41 | 0.56 | 1.08 | ₹52.97 |
| `R06_RS_DOWN_MARKET` | 1.16 | 0.65 | 0.97 | ₹-2.15 | 0.47 | 0.94 | ₹44.17 |
| `R07_POST_ANN_MOMENTUM` | 1.15 | 0.77 | 1.14 | ₹13.91 | 0.65 | 1.13 | ₹46.71 |
| `R08_BOARD_MEETING_DRIFT` | 1.12 | 0.73 | 1.18 | ₹16.98 | 0.65 | 1.12 | ₹53.04 |
| `R09_AFTERNOON_BREAKOUT_TOD` | 1.46 | 0.65 | 1.25 | ₹12.03 | 0.46 | 1.29 | ₹34.87 |
| `R10_DESK_CONFLUENCE_CHIEF` | 0.97 | 0.55 | 1.00 | ₹0.39 | 0.51 | 1.02 | ₹37.79 |

Takeaway: `R01_ORB15_VOL_VIX` has a real holdout gross edge (PF 1.36, +₹32/trade) that costs erase (0.76 after cost). `R09` has a smaller gross edge (1.25). `R07`/`R08` are modestly positive gross (1.14 / 1.18). `R03` and `R10` have no gross edge. No rule's gross edge is large enough to clear ~₹44–62 per round trip on ₹25,000.


---

## 5. Wider-Universe Data (15 liquid higher-volatility NSE stocks)

Download `src/extend_smartapi_parallel.py` finished at 18:12 IST on 23 Dec 2026: **all 15 of 15 wider stocks complete**, none missing. Coverage check: `src/verify_wider_coverage.py` -> `artifacts/wider_coverage_check.json`. Cross-check against free Yahoo daily closes: `src/crosscheck_yahoo_daily.py` -> `artifacts/wider_yahoo_crosscheck.json`.

| Symbol | Rows | Days | First | Last | Missing ref days | Days < 300 bars | Bad OHLC | Dup timestamps |
|---|---:|---:|---|---|---:|---:|---:|---:|
| ADANIENT | 939,562 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 22 | 0 | 0 |
| ADANIPORTS | 940,559 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| BANKBARODA | 940,591 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| BEL | 940,990 | 2527 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| BHEL | 940,561 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| CANBK | 940,498 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| DLF | 940,565 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| HINDALCO | 940,556 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| INDUSINDBK | 940,539 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| JINDALSTEL | 940,410 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| JSWSTEEL | 940,974 | 2525 | 2016-10-03 | 2026-12-23 | 1 | 22 | 0 | 0 |
| PFC | 940,335 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| PNB | 940,587 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |
| RECLTD | 941,080 | 2527 | 2016-10-03 | 2026-12-23 | 0 | 24 | 0 | 0 |
| VEDL | 940,528 | 2525 | 2016-10-03 | 2026-12-23 | 0 | 23 | 0 | 0 |

Notes: the ~22–24 short days per stock are mostly special sessions (e.g. Muhurat trading) and partial sessions, also present in the reference. The backtest calendar comes from NIFTY 50, which includes 2020-11-10 and 2021-01-25 (RELIANCE does not), so the extra BEL/RECLTD days on those dates are used normally. JSWSTEEL lacks the 2016-10-30 Muhurat session, which is immaterial.

### Data-quality repair: partial split/bonus adjustment in SmartAPI history

Cross-checking daily closes against Yahoo showed four symbols where an early segment of the SmartAPI history was **not** adjusted for a later bonus/split, creating a false overnight crash on an arbitrary date (not the ex-date). These were repaired by `src/repair_split_discontinuities.py` (raw files backed up in `data/raw_unadjusted_backup/`, log `artifacts/split_repair_log.json`); after repair all four track Yahoo within ~2%.

| Symbol | Break date | Adjustment applied before break | Cause |
|---|---|---|---|
| BEL | 2020-09-10 | OHLC / 3, volume x 1 | Bonus 2:1 ex 15-Sep-2022; pre-2020-09-10 segment unadjusted |
| CANBK | 2022-05-10 | OHLC / 5, volume x 5 | Split 5:1 ex 15-May-2024; pre-2022-05-10 segment unadjusted |
| PFC | 2021-09-16 | OHLC / 1.25, volume x 1.25 | Bonus 1:4 ex 21-Sep-2023; pre-2021-09-16 segment unadjusted (price x1.25, volume x0.8) |
| RECLTD | 2020-08-13 | OHLC / 1.333, volume x 1.333 | Bonus 1:3 ex 17-Aug-2022; pre-2020-08-13 segment unadjusted (price x4/3, volume x0.75) |

Not repaired, deliberately: **VEDL** shows a SmartAPI-vs-Yahoo ratio change on 2026-04-30 (demerger ex-date), but the SmartAPI series itself is continuous across that date (demerger-adjusted), so it is a Yahoo difference, not a SmartAPI break. **ADANIENT** shows adjustment-factor drift vs Yahoo around its 2018 schemes of arrangement (up to ~10%), but its own overnight gaps stay below 15%, so no break was repaired. **RELIANCE** (original universe) has a SmartAPI overnight drop of about −9% on 2022-01-05 that Yahoo does not show; the original 15-stock results were not re-run.


---

## 6. Wider-Universe Backtests (Simulated)

Engine: `src/backtest_wider_1m.py` (R01–R10 copied unchanged from `src/backtest_1m.py`; R11–R14 as pre-declared in DESIGN.md). Output: `artifacts/backtest_wider_results.json`, run log `artifacts/backtest_wider_run.log`, tables `artifacts/wider_results_tables.md`.

- Holdout now runs to **2026-12-23** (data extended), vs 2026-12-02 in sections 1–3.
- Gross = zero cost and zero slippage, simulated as its own ₹25,000 portfolio (position sizing differs slightly from the after-cost run, so trade counts can differ by a few).
- ₹25,000 capital, 100% cash, max 1 position, ₹250 daily loss limit, 15:15 square-off, signal at minute m filled at m+1 open.
- **Trial count:** 834 before this stage + 14 rules on Wider-15 + 14 rules on Combined-30 (the script evaluated R11–R14 on Combined-30 as well as R01–R10, so all 14 are counted) = **862 cumulative trials**. DSR uses N = 862. Gate unchanged.
- R10 breadth filter: on Wider-15 it requires ≥ 10 valid stocks (same as original); on Combined-30 it requires ≥ 19 of 30 (65%), a proportional adaptation.

### Wider-15 higher-volatility universe (15 stocks): Holdout 2022-01-01 to 2026-12-23

| Rule | HO Gross PF | HO Gross avg/trade | HO trades | HO win rate | HO after-cost PF | HO net P&L | HO max DD | HO WF positive | HO DSR | Gate (after cost) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `R01_ORB15_VOL_VIX` | 1.29 | ₹35.35 | 457 | 37.2% | 0.84 | ₹-9,042.76 | -46.9% | 40% (10w) | 0.000 | **FAIL** |
| `R02_ORB30_GLOBAL_TAILWIND` | 1.04 | ₹4.34 | 523 | 31.0% | 0.63 | ₹-17,311.27 | -69.4% | 10% (10w) | 0.000 | **FAIL** |
| `R03_VWAP_PULLBACK_TREND` | 1.01 | ₹0.60 | 1356 | 35.2% | 0.54 | ₹-23,703.11 | -94.9% | 0% (10w) | 0.000 | **FAIL** |
| `R04_GAP_AND_GO_GLOBAL` | 1.26 | ₹30.86 | 274 | 35.8% | 0.82 | ₹-6,393.15 | -34.3% | 20% (10w) | 0.000 | **FAIL** |
| `R05_GAP_FADE_OVEREXTENDED` | 1.09 | ₹10.11 | 125 | 41.6% | 0.65 | ₹-5,272.82 | -21.6% | 20% (10w) | 0.000 | **FAIL** |
| `R06_RS_DOWN_MARKET` | 1.07 | ₹7.74 | 217 | 35.5% | 0.65 | ₹-9,281.08 | -39.6% | 10% (10w) | 0.000 | **FAIL** |
| `R07_POST_ANN_MOMENTUM` | 1.44 | ₹52.16 | 209 | 37.8% | 0.94 | ₹-1,532.31 | -15.4% | 50% (10w) | 0.000 | **FAIL** |
| `R08_BOARD_MEETING_DRIFT` | 1.28 | ₹33.39 | 133 | 31.6% | 0.82 | ₹-3,567.19 | -18.1% | 30% (10w) | 0.000 | **FAIL** |
| `R09_AFTERNOON_BREAKOUT_TOD` | 1.35 | ₹21.92 | 621 | 34.6% | 0.64 | ₹-15,526.46 | -63.6% | 10% (10w) | 0.000 | **FAIL** |
| `R10_DESK_CONFLUENCE_CHIEF` | 1.07 | ₹7.58 | 511 | 37.0% | 0.63 | ₹-16,549.35 | -67.1% | 10% (10w) | 0.000 | **FAIL** |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 1.24 | ₹23.66 | 309 | 42.1% | 0.85 | ₹-4,920.68 | -27.7% | 40% (10w) | 0.000 | **FAIL** |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 1.71 | ₹67.65 | 79 | 46.8% | 1.22 | ₹1,743.78 | -5.0% | 40% (10w) | 0.006 | **FAIL** |
| `R13_OPENING_RANGE_EXPANSION_RS` | 1.58 | ₹49.49 | 341 | 45.8% | 1.09 | ₹2,703.24 | -17.8% | 70% (10w) | 0.004 | **FAIL** |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 1.47 | ₹51.58 | 35 | 37.1% | 1.07 | ₹301.05 | -6.1% | 56% (9w) | 0.001 | **FAIL** |

### Wider-15 higher-volatility universe: Train 2016-10-03 to 2021-12-31 (gross and realistic after cost)

| Rule | Train trades | Train Gross PF | Train Gross net | Train after-cost PF | Train after-cost win rate | Train after-cost net | Train after-cost max DD | Train WF positive |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `R01_ORB15_VOL_VIX` | 445 | 1.00 | ₹-273.57 | 0.70 | 31.0% | ₹-16,697.00 | -68.6% | 18% (11w) |
| `R02_ORB30_GLOBAL_TAILWIND` | 581 | 1.16 | ₹11,832.38 | 0.72 | 29.3% | ₹-15,846.84 | -66.8% | 27% (11w) |
| `R03_VWAP_PULLBACK_TREND` | 1699 | 0.88 | ₹-14,043.76 | 0.46 | 31.8% | ₹-24,737.45 | -99.0% | 0% (11w) |
| `R04_GAP_AND_GO_GLOBAL` | 377 | 0.87 | ₹-6,762.77 | 0.59 | 28.9% | ₹-17,572.16 | -71.1% | 9% (11w) |
| `R05_GAP_FADE_OVEREXTENDED` | 166 | 1.47 | ₹9,105.20 | 0.94 | 42.2% | ₹-1,341.17 | -16.1% | 45% (11w) |
| `R06_RS_DOWN_MARKET` | 329 | 0.75 | ₹-8,286.78 | 0.45 | 21.3% | ₹-17,638.17 | -71.1% | 9% (11w) |
| `R07_POST_ANN_MOMENTUM` | 200 | 0.62 | ₹-10,688.30 | 0.44 | 20.5% | ₹-15,936.39 | -63.7% | 9% (11w) |
| `R08_BOARD_MEETING_DRIFT` | 172 | 0.39 | ₹-11,989.45 | 0.24 | 16.3% | ₹-16,425.82 | -65.7% | 0% (11w) |
| `R09_AFTERNOON_BREAKOUT_TOD` | 693 | 1.38 | ₹20,390.67 | 0.66 | 33.8% | ₹-15,056.34 | -63.7% | 18% (11w) |
| `R10_DESK_CONFLUENCE_CHIEF` | 460 | 0.92 | ₹-4,558.78 | 0.59 | 33.5% | ₹-18,371.43 | -74.4% | 9% (11w) |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 272 | 0.95 | ₹-1,925.47 | 0.69 | 35.3% | ₹-11,403.77 | -49.6% | 18% (11w) |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 48 | 0.99 | ₹-32.62 | 0.76 | 29.2% | ₹-1,676.61 | -9.2% | 36% (11w) |
| `R13_OPENING_RANGE_EXPANSION_RS` | 372 | 1.06 | ₹2,692.12 | 0.77 | 38.4% | ₹-10,739.42 | -47.6% | 27% (11w) |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 50 | 0.27 | ₹-5,982.25 | 0.18 | 18.0% | ₹-7,018.50 | -28.1% | 9% (11w) |

### Wider-15 higher-volatility universe: Holdout at zero brokerage (₹43.87 RT, sensitivity only)

| Rule | Trades | PF | Net P&L | Max DD | WF positive | DSR | Gate |
|---|---:|---:|---:|---:|---:|---:|---|
| `R01_ORB15_VOL_VIX` | 457 | 0.95 | ₹-2,873.84 | -34.3% | 40% | 0.000 | FAIL |
| `R02_ORB30_GLOBAL_TAILWIND` | 523 | 0.73 | ₹-14,028.66 | -56.4% | 20% | 0.000 | FAIL |
| `R03_VWAP_PULLBACK_TREND` | 1365 | 0.64 | ₹-22,293.66 | -89.4% | 0% | 0.000 | FAIL |
| `R04_GAP_AND_GO_GLOBAL` | 274 | 0.92 | ₹-2,649.87 | -23.2% | 30% | 0.000 | FAIL |
| `R05_GAP_FADE_OVEREXTENDED` | 125 | 0.75 | ₹-3,525.27 | -15.1% | 20% | 0.000 | FAIL |
| `R06_RS_DOWN_MARKET` | 217 | 0.73 | ₹-6,779.04 | -32.7% | 20% | 0.000 | FAIL |
| `R07_POST_ANN_MOMENTUM` | 209 | 1.05 | ₹1,381.07 | -12.0% | 70% | 0.002 | FAIL |
| `R08_BOARD_MEETING_DRIFT` | 133 | 0.93 | ₹-1,318.55 | -13.4% | 30% | 0.000 | FAIL |
| `R09_AFTERNOON_BREAKOUT_TOD` | 621 | 0.77 | ₹-10,459.62 | -44.5% | 20% | 0.000 | FAIL |
| `R10_DESK_CONFLUENCE_CHIEF` | 512 | 0.72 | ₹-12,987.00 | -54.2% | 10% | 0.000 | FAIL |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 309 | 0.94 | ₹-1,774.09 | -21.6% | 40% | 0.000 | FAIL |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 79 | 1.34 | ₹2,562.18 | -4.4% | 50% | 0.017 | FAIL |
| `R13_OPENING_RANGE_EXPANSION_RS` | 341 | 1.21 | ₹6,082.23 | -13.5% | 70% | 0.033 | FAIL |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 35 | 1.18 | ₹689.66 | -5.2% | 56% | 0.002 | FAIL |

#### Wider-15 higher-volatility universe: gate failure reasons (realistic after cost)

- `R01_ORB15_VOL_VIX`: pf<=1.30 (0.837); max_dd<-25% (-46.9%); wf_pos<60% (40.0%); dsr<0.95 (0.0000)
- `R02_ORB30_GLOBAL_TAILWIND`: pf<=1.30 (0.634); max_dd<-25% (-69.4%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R03_VWAP_PULLBACK_TREND`: pf<=1.30 (0.539); max_dd<-25% (-94.9%); wf_pos<60% (0.0%); dsr<0.95 (0.0000)
- `R04_GAP_AND_GO_GLOBAL`: pf<=1.30 (0.816); max_dd<-25% (-34.3%); wf_pos<60% (20.0%); dsr<0.95 (0.0000)
- `R05_GAP_FADE_OVEREXTENDED`: pf<=1.30 (0.645); wf_pos<60% (20.0%); dsr<0.95 (0.0000)
- `R06_RS_DOWN_MARKET`: pf<=1.30 (0.645); max_dd<-25% (-39.6%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R07_POST_ANN_MOMENTUM`: pf<=1.30 (0.943); wf_pos<60% (50.0%); dsr<0.95 (0.0002)
- `R08_BOARD_MEETING_DRIFT`: pf<=1.30 (0.819); wf_pos<60% (30.0%); dsr<0.95 (0.0000)
- `R09_AFTERNOON_BREAKOUT_TOD`: pf<=1.30 (0.639); max_dd<-25% (-63.6%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R10_DESK_CONFLUENCE_CHIEF`: pf<=1.30 (0.626); max_dd<-25% (-67.1%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R11_HIGH_VOL_ORB15_WIDE_STOP`: pf<=1.30 (0.847); max_dd<-25% (-27.7%); wf_pos<60% (40.0%); dsr<0.95 (0.0000)
- `R12_EVENT_GAP_ORB15_CONTINUATION`: pf<=1.30 (1.221); wf_pos<60% (40.0%); dsr<0.95 (0.0064)
- `R13_OPENING_RANGE_EXPANSION_RS`: pf<=1.30 (1.087); dsr<0.95 (0.0044)
- `R14_BOARD_MEETING_HIGH_VOL_ORB`: pf<=1.30 (1.075); wf_pos<60% (55.6%); dsr<0.95 (0.0012)

### Combined-30 universe (30 stocks): Holdout 2022-01-01 to 2026-12-23

| Rule | HO Gross PF | HO Gross avg/trade | HO trades | HO win rate | HO after-cost PF | HO net P&L | HO max DD | HO WF positive | HO DSR | Gate (after cost) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `R01_ORB15_VOL_VIX` | 1.29 | ₹30.67 | 667 | 38.5% | 0.79 | ₹-13,484.22 | -61.8% | 20% (10w) | 0.000 | **FAIL** |
| `R02_ORB30_GLOBAL_TAILWIND` | 1.10 | ₹9.49 | 563 | 32.9% | 0.62 | ₹-17,045.35 | -69.8% | 0% (10w) | 0.000 | **FAIL** |
| `R03_VWAP_PULLBACK_TREND` | 0.94 | ₹-4.35 | 1466 | 34.2% | 0.47 | ₹-24,136.29 | -96.6% | 0% (10w) | 0.000 | **FAIL** |
| `R04_GAP_AND_GO_GLOBAL` | 1.28 | ₹30.51 | 338 | 35.5% | 0.80 | ₹-7,860.85 | -41.7% | 10% (10w) | 0.000 | **FAIL** |
| `R05_GAP_FADE_OVEREXTENDED` | 1.10 | ₹10.16 | 183 | 41.0% | 0.63 | ₹-7,533.34 | -30.2% | 10% (10w) | 0.000 | **FAIL** |
| `R06_RS_DOWN_MARKET` | 1.01 | ₹0.77 | 316 | 33.2% | 0.59 | ₹-13,183.88 | -54.6% | 0% (10w) | 0.000 | **FAIL** |
| `R07_POST_ANN_MOMENTUM` | 1.33 | ₹36.04 | 404 | 37.9% | 0.82 | ₹-7,957.54 | -36.5% | 30% (10w) | 0.000 | **FAIL** |
| `R08_BOARD_MEETING_DRIFT` | 1.19 | ₹20.48 | 225 | 33.8% | 0.72 | ₹-8,026.61 | -35.6% | 20% (10w) | 0.000 | **FAIL** |
| `R09_AFTERNOON_BREAKOUT_TOD` | 1.40 | ₹20.76 | 719 | 33.5% | 0.58 | ₹-16,824.49 | -67.6% | 10% (10w) | 0.000 | **FAIL** |
| `R10_DESK_CONFLUENCE_CHIEF` | 1.01 | ₹1.13 | 580 | 34.3% | 0.59 | ₹-18,616.01 | -75.3% | 0% (10w) | 0.000 | **FAIL** |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 1.37 | ₹31.28 | 472 | 44.1% | 0.90 | ₹-4,442.05 | -33.4% | 50% (10w) | 0.000 | **FAIL** |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 1.48 | ₹45.24 | 138 | 46.4% | 1.02 | ₹261.88 | -10.0% | 30% (10w) | 0.001 | **FAIL** |
| `R13_OPENING_RANGE_EXPANSION_RS` | 1.40 | ₹31.91 | 508 | 43.5% | 0.92 | ₹-3,385.79 | -28.6% | 40% (10w) | 0.000 | **FAIL** |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 1.26 | ₹28.43 | 58 | 37.9% | 0.83 | ₹-1,137.21 | -10.9% | 30% (10w) | 0.000 | **FAIL** |

### Combined-30 universe: Train 2016-10-03 to 2021-12-31 (gross and realistic after cost)

| Rule | Train trades | Train Gross PF | Train Gross net | Train after-cost PF | Train after-cost win rate | Train after-cost net | Train after-cost max DD | Train WF positive |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `R01_ORB15_VOL_VIX` | 587 | 1.13 | ₹9,758.79 | 0.77 | 33.7% | ₹-15,758.85 | -69.6% | 27% (11w) |
| `R02_ORB30_GLOBAL_TAILWIND` | 631 | 1.18 | ₹11,643.09 | 0.66 | 29.9% | ₹-17,081.60 | -70.7% | 18% (11w) |
| `R03_VWAP_PULLBACK_TREND` | 1820 | 0.95 | ₹-6,809.58 | 0.46 | 31.6% | ₹-24,752.20 | -99.0% | 0% (11w) |
| `R04_GAP_AND_GO_GLOBAL` | 467 | 1.06 | ₹4,004.36 | 0.71 | 31.3% | ₹-15,602.30 | -64.3% | 18% (11w) |
| `R05_GAP_FADE_OVEREXTENDED` | 211 | 1.37 | ₹8,751.19 | 0.84 | 37.9% | ₹-4,379.91 | -25.2% | 18% (11w) |
| `R06_RS_DOWN_MARKET` | 436 | 0.92 | ₹-3,050.30 | 0.50 | 26.8% | ₹-17,092.51 | -70.9% | 9% (11w) |
| `R07_POST_ANN_MOMENTUM` | 458 | 0.97 | ₹-1,891.62 | 0.70 | 29.9% | ₹-17,081.77 | -69.3% | 18% (11w) |
| `R08_BOARD_MEETING_DRIFT` | 276 | 0.63 | ₹-11,254.85 | 0.41 | 21.4% | ₹-17,888.22 | -71.5% | 0% (11w) |
| `R09_AFTERNOON_BREAKOUT_TOD` | 832 | 1.36 | ₹20,923.75 | 0.63 | 34.9% | ₹-17,575.52 | -70.6% | 9% (11w) |
| `R10_DESK_CONFLUENCE_CHIEF` | 503 | 0.92 | ₹-4,276.44 | 0.55 | 34.2% | ₹-18,570.79 | -74.7% | 18% (11w) |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 398 | 1.35 | ₹14,927.38 | 0.95 | 41.5% | ₹-2,347.68 | -26.0% | 55% (11w) |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 119 | 1.25 | ₹3,447.98 | 0.91 | 37.8% | ₹-1,307.62 | -16.0% | 45% (11w) |
| `R13_OPENING_RANGE_EXPANSION_RS` | 583 | 1.21 | ₹13,239.52 | 0.87 | 40.0% | ₹-8,921.45 | -44.5% | 36% (11w) |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 87 | 0.39 | ₹-8,086.41 | 0.26 | 24.1% | ₹-10,309.08 | -41.2% | 9% (11w) |

### Combined-30 universe: Holdout at zero brokerage (₹43.87 RT, sensitivity only)

| Rule | Trades | PF | Net P&L | Max DD | WF positive | DSR | Gate |
|---|---:|---:|---:|---:|---:|---:|---|
| `R01_ORB15_VOL_VIX` | 667 | 0.90 | ₹-6,532.03 | -43.0% | 30% | 0.000 | FAIL |
| `R02_ORB30_GLOBAL_TAILWIND` | 562 | 0.72 | ₹-13,376.31 | -56.7% | 10% | 0.000 | FAIL |
| `R03_VWAP_PULLBACK_TREND` | 1487 | 0.57 | ₹-23,147.45 | -92.7% | 0% | 0.000 | FAIL |
| `R04_GAP_AND_GO_GLOBAL` | 338 | 0.91 | ₹-3,337.94 | -28.7% | 40% | 0.000 | FAIL |
| `R05_GAP_FADE_OVEREXTENDED` | 183 | 0.73 | ₹-5,236.98 | -21.2% | 30% | 0.000 | FAIL |
| `R06_RS_DOWN_MARKET` | 316 | 0.68 | ₹-10,475.08 | -44.9% | 10% | 0.000 | FAIL |
| `R07_POST_ANN_MOMENTUM` | 404 | 0.94 | ₹-2,647.70 | -19.8% | 40% | 0.000 | FAIL |
| `R08_BOARD_MEETING_DRIFT` | 225 | 0.82 | ₹-5,096.48 | -24.8% | 30% | 0.000 | FAIL |
| `R09_AFTERNOON_BREAKOUT_TOD` | 719 | 0.73 | ₹-11,685.36 | -47.8% | 20% | 0.000 | FAIL |
| `R10_DESK_CONFLUENCE_CHIEF` | 580 | 0.69 | ₹-15,671.63 | -64.2% | 10% | 0.000 | FAIL |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 472 | 1.01 | ₹293.75 | -23.9% | 50% | 0.001 | FAIL |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 138 | 1.14 | ₹1,736.91 | -9.1% | 50% | 0.005 | FAIL |
| `R13_OPENING_RANGE_EXPANSION_RS` | 509 | 1.04 | ₹1,542.88 | -20.4% | 70% | 0.002 | FAIL |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 58 | 0.93 | ₹-453.52 | -9.5% | 40% | 0.000 | FAIL |

#### Combined-30 universe: gate failure reasons (realistic after cost)

- `R01_ORB15_VOL_VIX`: pf<=1.30 (0.792); max_dd<-25% (-61.8%); wf_pos<60% (20.0%); dsr<0.95 (0.0000)
- `R02_ORB30_GLOBAL_TAILWIND`: pf<=1.30 (0.62); max_dd<-25% (-69.8%); wf_pos<60% (0.0%); dsr<0.95 (0.0000)
- `R03_VWAP_PULLBACK_TREND`: pf<=1.30 (0.471); max_dd<-25% (-96.6%); wf_pos<60% (0.0%); dsr<0.95 (0.0000)
- `R04_GAP_AND_GO_GLOBAL`: pf<=1.30 (0.802); max_dd<-25% (-41.7%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R05_GAP_FADE_OVEREXTENDED`: pf<=1.30 (0.629); max_dd<-25% (-30.2%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R06_RS_DOWN_MARKET`: pf<=1.30 (0.586); max_dd<-25% (-54.6%); wf_pos<60% (0.0%); dsr<0.95 (0.0000)
- `R07_POST_ANN_MOMENTUM`: pf<=1.30 (0.822); max_dd<-25% (-36.5%); wf_pos<60% (30.0%); dsr<0.95 (0.0000)
- `R08_BOARD_MEETING_DRIFT`: pf<=1.30 (0.716); max_dd<-25% (-35.6%); wf_pos<60% (20.0%); dsr<0.95 (0.0000)
- `R09_AFTERNOON_BREAKOUT_TOD`: pf<=1.30 (0.578); max_dd<-25% (-67.6%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R10_DESK_CONFLUENCE_CHIEF`: pf<=1.30 (0.593); max_dd<-25% (-75.3%); wf_pos<60% (0.0%); dsr<0.95 (0.0000)
- `R11_HIGH_VOL_ORB15_WIDE_STOP`: pf<=1.30 (0.897); max_dd<-25% (-33.4%); wf_pos<60% (50.0%); dsr<0.95 (0.0000)
- `R12_EVENT_GAP_ORB15_CONTINUATION`: pf<=1.30 (1.019); wf_pos<60% (30.0%); dsr<0.95 (0.0009)
- `R13_OPENING_RANGE_EXPANSION_RS`: pf<=1.30 (0.923); max_dd<-25% (-28.6%); wf_pos<60% (40.0%); dsr<0.95 (0.0001)
- `R14_BOARD_MEETING_HIGH_VOL_ORB`: pf<=1.30 (0.829); wf_pos<60% (30.0%); dsr<0.95 (0.0001)


### Wider-universe verdict

- **0 of 14 rules pass on Wider-15, and 0 of 14 pass on Combined-30**, after realistic costs. None passes even at zero brokerage.
- Best after-cost holdout result: `R12_EVENT_GAP_ORB15_CONTINUATION` on Wider-15, PF 1.22, 79 trades, +₹1,743.78, max DD −5.0%, WF 40%, DSR 0.006 — fails PF, walk-forward and DSR. `R13_OPENING_RANGE_EXPANSION_RS` on Wider-15: PF 1.09, +₹2,703.24, WF 70%, but PF ≤ 1.30 and DSR 0.004.
- Train does not support the holdout gross edges of R12/R13/R14 on Wider-15 (train gross PF 0.99, 1.06, 0.27), so the holdout gross edge is not stable across periods.
- The daily paper runner is unchanged and stays **NO TRADE**.
