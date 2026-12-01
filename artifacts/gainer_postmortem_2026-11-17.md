# 17 November 2026 gainer post-mortem

Paper only. No order was sent. The gate was not changed. Nothing is enabled for the 18 November paper open.

The tape is the official NSE and BSE cash files for 16 and 17 November 2026. A move past 20%, or a bar wider than 10% of the previous close, was set aside (98 names). The names below are the clean close-to-close leaders, plus the four names asked for.

## Gap versus the tradable move

The gap is the previous close to the official open. It is known only when that open prints. Buying that same print is not an entry after the signal. The open-to-close piece is the part that could be bought at the open and sold at the close.

| Name | Exchange | Close vs previous | Gap | Open to close |
|---|---|---:|---:|---:|
| TTKHLTCARE | NSE | +18.47% | +15.33% | +2.73% |
| TTKHLTCARE | BSE | +18.57% | +15.43% | +2.73% |
| FLEXITUFF | NSE | +9.89% | +9.89% | 0.00% |
| FLEXITUFF | BSE | +9.80% | +9.61% | +0.18% |
| NRL | NSE | +8.24% | +1.43% | +6.71% |
| WELSPUNLIV | NSE | +7.92% | 0.00% | +7.92% |
| WELSPUNLIV | BSE | +7.75% | −0.26% | +8.04% |
| SURYALA | BSE | +8.30% | +9.22% | −0.84% |
| KPIGREEN | NSE | +7.75% | +1.02% | +6.66% |
| SGFIN | NSE | +7.23% | +0.50% | +6.70% |
| MMLF | BSE | +9.91% | +9.91% | 0.00% |

TTKHLTCARE and FLEXITUFF did almost all of the move in the gap. WELSPUNLIV did almost all of it after the open. NRL, KPIGREEN, and SGFIN did most of it after the open. MMLF and the NSE FLEXITUFF print did not trade higher after the open. MMLF had no NSE cash print in the files read here.

## What was knowable before the open

Prior-close facts use the 16 November bar and the history before it. A filing time before 17 November 09:15 is pre-open. The opening gap is at-open, not before it. Nothing in this table uses the 17 November close.

Thresholds already in the code, not fitted to this day: a prior-day rise of at least 2%, volume at least twice the prior 20-session median (that day excluded), delivery at least 50 and at least 1.5 times its prior 20-session median, a close at least 95% of the prior 252-session high, and a close at least 95% of that same day's high.

| Name | Prior day | Volume 2× | Delivery on 16 Nov | Delivery spike | Close / day's high | 20-session high break | Within 5% of 252-session high | Bulk or block buy in the prior 5 sessions |
|---|---:|---|---|---:|---|---|---|---|
| TTKHLTCARE | −1.4% | no | 62.6% | no (median 57.8%) | 99.0% yes | no | no | no |
| FLEXITUFF | +9.9% | yes, about 9× | 90.4% | not computed (4 prior EQ prints) | 100% yes | no | not enough history | no |
| NRL | +2.3% | no | 58.8% | not computed (no prior EQ delivery prints) | 94.2% no | not used | not used | no |
| WELSPUNLIV | −1.6% | no | 36.3% | no (median 34.8%) | 98.4% yes | no | no | no |
| SURYALA | +9.2% | yes | 61.0% | no (median 93.8%) | 92.4% no | yes, on a short history | not enough history | no |
| KPIGREEN | −7.2% | yes | 39.6% | no | 93.5% no | no | no | yes, 9 Nov, buys and sells |
| SGFIN | +6.0% | yes | 36.2% | no | 97.4% yes | no | yes | no |

NRL was series BE on 13 November and series EQ on 16 November. An EQ-only 20-session high skips those BE days, so that breakout was not treated as a signal. Delivery files for the prior sessions have no EQ row for NRL, so a delivery spike was not computed.

Filings on the NSE feed with a timestamp before 17 November 09:15:

- TTKHLTCARE, 16 November 15:39, Trading Window.
- FLEXITUFF, 13 November 18:54, Price movement. A second "Price movement" filing at 16:08 on 17 November is after the move.
- NRL, 15 November 23:16, Investor Presentation, and 16 November 17:41, Analysts / Institutional Investor Meet.
- WELSPUNLIV, 16 November 17:47, Analysts / Institutional Investor Meet.
- KPIGREEN had several filings on 13 and 14 November, including an analyst meeting and a monitoring-agency report.
- SGFIN, 13 November 17:06, General Updates.

A subject line is not a measured result beat. BSE filings were not read. The BSE announcement API has been returning HTTP 403.

Not in hand, so not a signal:

- Sector or peer moves. No point-in-time membership file. The 16 November official index closes were Nifty Bank +0.89%, Nifty IT +0.03%, Nifty FMCG +1.87%, Nifty Pharma −1.53%. Those levels were not turned into a stock list.
- Circuit-band history. A current `sec_list.csv` (Symbol, Series, Band) was reachable after this session. It is not a history as of the 16 November close, so it was not used. A dated circuit file for 16 November returned an HTML page.
- Early volume and the opening range. The free tape has the official open and the close, and no print between them.
- Paid minute history. Kite Connect was not subscribed.

The opening gap itself was visible only at the official open. It flagged TTKHLTCARE and FLEXITUFF, and it was the whole move. It was not a pre-open signal, and it is not a tradable entry at that same print.

## Rules already scored

These fired on at least two of the clean leaders and were already tested on 2016–2021. They were not tested again.

| Already scored rule | Who it fitted on 16 Nov | Prior gate |
|---|---|---|
| Prior day up at least 2% | FLEXITUFF, NRL, SURYALA, SGFIN | Failed. 1,043 trades, profit factor 0.43, average about −₹1,000. |
| Volume at least 2× its prior median | FLEXITUFF, SURYALA, KPIGREEN, SGFIN | Failed. 1,155 trades, profit factor 0.46, average about −₹905. |
| Delivery at least 50, without the spike test | TTKHLTCARE, FLEXITUFF, NRL, SURYALA | Failed. 1,294 trades, profit factor 0.43, average about −₹812. The stricter spike, 50 and 1.5× the prior median, fired for none of the names with 20 prior prints. |
| Close within 5% of the prior 252-session high | SGFIN, and NRL only if the BE days are ignored | Failed. 1,023 trades, profit factor 0.43. |
| Any announcement, a results subject, or a board or investor subject | Several of these names had a filing | Failed in the pre-move study at 737 trials. None of those rules passed. |
| Bulk or block buy in five sessions | KPIGREEN only | Failed in the earlier gainer and pre-move books. |

## New rule tested

One pattern was not already a trial and fitted at least two leaders: the 16 November close was at least 95% of that day's high. It fitted TTKHLTCARE, FLEXITUFF, WELSPUNLIV, and SGFIN. It did not fit NRL.

The test buys the next open and sells that close, one liquid NSE EQ name a day, the highest signal-day turnover, intraday square-off costs, no leverage. The gate is 2016–2021 at ₹10,00,000. Deflated Sharpe uses 778 trials, the previous 777 plus this one. 2022 through 17 November 2026 is a holdout and is not a pass.

| | Trades | Hit rate | Profit factor | Average trade | Drawdown | Walk-forward positive | Deflated Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2016–2021, ₹10,00,000 | 1,177 | 37.6% | 0.63 | −₹57 (−0.37%) | −1.1% | 17 of 17 | about 0 |
| Same signals, ₹25,000 | 1,035 | 37.2% |  | −₹24 |  |  |  |
| Same signals, ₹500 | 251 | 35.9% |  | −₹1.24 |  |  |  |
| Holdout, ₹10,00,000 | 182 | 42.3% | 0.65 | −₹2.36 |  |  | not a pass |

The account net on the ₹10,00,000 book was positive. The average trade was negative, so that account result is the idle liquid-fund credit, not a stock edge. The rule fails the profit-factor line, the positive-expectancy line, and the deflated Sharpe line.

## Enabled for the 18 November paper open

None. The ₹500 pilot still requires two independent families and a positive after-cost edge. No family is enabled. The ₹25,000 dip track stays unproven paper tracking and does not take a new rule from this post-mortem.
