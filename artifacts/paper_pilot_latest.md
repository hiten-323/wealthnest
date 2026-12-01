# Daily paper pilot

Session 2026-11-17. Phase settled. Decision NO_TRADE.
No live order was sent. No leverage, futures, options, or martingale.

Settled 2026-11-17 from the official cash bhavcopy. Decision NO_TRADE. Paper P&L 0.0. Ending balance 500.0. Shadow names 10. Data gaps: intraday_ticks_not_on_this_machine. The gate hurdles were not changed. No live order was sent.

Opening balance 500.0. Paper P&L 0.0. Ending balance 500.0.

## Reasons

- signal_combination_did_not_clear_gate
- confirming_signals_missing:promoter_or_institution,delivery_spike,trend,quality_value,liquidity,surveillance_clear
- expected_net_edge_not_established
- independent_signals_do_not_agree

## Gainer patterns

The lists are the day's outcome. Prior return and price band use the previous session's close. The opening gap is part of today's move, not a prior-close signal. History-dependent features are blocked on a two-session tape. A rule flags a name only when that rule passed the gate.

Large jumps set aside: 98. Enabled rules: none. Flagged in advance: 0.
Among the union of the top lists, prior-day green 52.1%, prior-day move of at least 2% 28.2%, prior close at or under ₹100 16.9%, prior close from ₹100 to ₹500 45.1%. Opened above the previous close 57.7%. That gap is part of the move.

Top close versus previous close:

| Symbol | Exchange | Close vs previous | Open to close |
|---|---|---:|---:|
| TTKHLTCARE | BSE | 18.57% | 2.73% |
| TTKHLTCARE | NSE | 18.47% | 2.73% |
| MMLF | BSE | 9.91% | 0.00% |
| FLEXITUFF | NSE | 9.89% | 0.00% |
| FLEXITUFF | BSE | 9.80% | 0.18% |
| SURYALA | BSE | 8.30% | -0.84% |
| NRL | NSE | 8.24% | 6.71% |
| WELSPUNLIV | NSE | 7.92% | 7.92% |
| KPIGREEN | BSE | 7.88% | 7.16% |
| WELSPUNLIV | BSE | 7.75% | 8.04% |

Top open to close:

| Symbol | Exchange | Close vs previous | Open to close |
|---|---|---:|---:|
| KALIND | BSE | 4.93% | 10.37% |
| AQYLON | BSE | 3.77% | 8.91% |
| WEL | BSE | 4.99% | 8.85% |
| WELSPUNLIV | BSE | 7.75% | 8.04% |
| WELSPUNLIV | NSE | 7.92% | 7.92% |
| KMSUGAR | BSE | 6.15% | 7.90% |
| SGFIN | BSE | 7.08% | 7.54% |
| GPTINFRA | BSE | 0.94% | 7.23% |
| KPIGREEN | BSE | 7.88% | 7.16% |
| RAYMONDREL | BSE | 7.04% | 7.07% |

Not computed on this two-session tape: volume_surge, delivery_50, near_52w, bulk_5d, nifty_down, nifty_weak, sector_peer, announcements, results, news_events, market_cap, index_membership.


## Open-time signals

A gap of at least 1% is visible at the opening print. No price after that print is in the free tape, so nothing was filled and nothing is enabled. The later close is what happened. It is not the entry.

- BSOFT: gap 0.13%, gap flag False, later open-to-close -3.40%. Fill none. Auto trade False.
- MONEYVIEW: gap -0.86%, gap flag False, later open-to-close -1.14%. Fill none. Auto trade False.
- POONAWALLA: gap 0.41%, gap flag False, later open-to-close -0.38%. Fill none. Auto trade False.


## Dip track, ₹25,000, unproven

These three variants failed only the deflated Sharpe test. This forward book is unproven paper tracking. It is not a passed strategy.

Gate passed: False. Live order sent: False. New trials: 0.
Cash 25000.0. Open positions 0.

Signals:
- None.

Exits today:

- None.
Running balance ₹25000.0.

Pre-open flags versus today's NSE gainers:
- Dip signals that could be known before the open: none.
- Top NSE gainers also on that list: none.
- The opening gap and the early-volume window are not scored. They could not flag a name before the opening print.

## Sector indexes

Index closes are levels, not a constituent list. A name was not assigned to a sector from an undated membership file.

- Nifty Bank: close 62273.25, prior close 61575.9, change 1.13%.
- Nifty IT: close 31654.1, prior close 31941.05, change -0.90%.
- Nifty FMCG: close 47611.6, prior close 47708.1, change -0.20%.
- Nifty Pharma: close 28157.1, prior close 28098.4, change 0.21%.
- Nifty 50: close 25387.4, prior close 25291.1, change 0.38%.


## Shadow, highest turnover

| Rank | Symbol | Exchange | Open | Close | ₹500 P&L | ₹25,000 P&L |
|---|---|---|---:|---:|---:|---:|
| 1 | HDFCBANK | NSE | 811.0 | 814.95 | None | 75.6922 |
| 2 | BSE | NSE | 3940.0 | 3864.9 | None | -491.6353 |
| 3 | ICICIBANK | NSE | 1585.0 | 1598.7 | None | 163.5801 |
| 4 | FIRSTCRY | NSE | 157.85 | 178.97 | 62.4665 | 3289.904 |
| 5 | ANGELONE | NSE | 348.25 | 349.8 | 0.9374 | 66.5561 |
| 6 | NSE | BSE | 2090.15 | 2061.85 | None | -351.3352 |
| 7 | RELIANCE | NSE | 1339.0 | 1367.0 | None | 461.2117 |
| 8 | SBIN | NSE | 1092.0 | 1108.6 | None | 322.6856 |
| 9 | BHARTIARTL | NSE | 2162.5 | 2138.3 | None | -307.6761 |
| 10 | GROWW | NSE | 226.0 | 227.53 | 2.2639 | 124.5131 |

## Shadow, affordable at ₹500

| Rank | Symbol | Exchange | Open | Close | ₹500 P&L | ₹25,000 P&L |
|---|---|---|---:|---:|---:|---:|
| 1 | FIRSTCRY | NSE | 157.85 | 178.97 | 62.4665 | 3289.904 |
| 2 | ANGELONE | NSE | 348.25 | 349.8 | 0.9374 | 66.5561 |
| 3 | GROWW | NSE | 226.0 | 227.53 | 2.2639 | 124.5131 |
| 4 | ETERNAL | NSE | 371.5 | 375.05 | 2.8946 | 193.9409 |
| 5 | YATRA | NSE | 91.0 | 96.27 | 25.5256 | 1398.8039 |
| 6 | COALINDIA | NSE | 397.5 | 391.55 | -6.6416 | -411.7794 |
| 7 | ASHOKLEY | NSE | 168.51 | 160.5 | -16.5955 | -1228.0699 |
| 8 | PNB | NSE | 144.85 | 150.0 | 14.6723 | 841.2096 |
| 9 | KOTAKBANK | NSE | 494.5 | 497.25 | 1.8796 | 93.9803 |
| 10 | BLSPOLY | NSE | 269.0 | 275.5 | 6.0216 | 553.9854 |
