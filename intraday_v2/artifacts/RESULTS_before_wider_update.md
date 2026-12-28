# WealthNest Intraday v2 — After-Cost Backtest Results (Simulated)

> **All results below are simulated paper backtests on historical 1-minute NSE data.**
> **Simulated gains or losses are not real money. No strategy passed the validation gate.**
> **Desk Status:** `NO TRADE` (0 of 10 new intraday rules passed; cumulative **0 of 834 trials** passed).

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
