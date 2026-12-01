# Daily paper pilot

Session 2026-11-16. Phase settled. Decision NO_TRADE.
No live order was sent. No leverage, futures, options, or martingale.

Settled 2026-11-16 from the official cash bhavcopy. Decision NO_TRADE. Paper P&L 0.0. Ending balance 500.0. Shadow names 10. Data gaps: intraday_ticks_not_on_this_machine. The gate hurdles were not changed. No live order was sent.

Opening balance 500.0. Paper P&L 0.0. Ending balance 500.0.

## Reasons

- signal_combination_did_not_clear_gate
- confirming_signals_missing:promoter_or_institution,delivery_spike,trend,quality_value,liquidity,surveillance_clear
- expected_net_edge_not_established
- independent_signals_do_not_agree

## Gainer patterns

The lists are the day's outcome. Prior return and price band use the previous session's close. The opening gap is part of today's move, not a prior-close signal. History-dependent features are blocked on a two-session tape. A rule flags a name only when that rule passed the gate.

Large jumps set aside: 176. Enabled rules: none. Flagged in advance: 0.
Among the union of the top lists, prior-day green 63.2%, prior-day move of at least 2% 27.6%, prior close at or under ₹100 27.6%, prior close from ₹100 to ₹500 38.2%. Opened above the previous close 70.1%. That gap is part of the move.

Top close versus previous close:

| Symbol | Exchange | Close vs previous | Open to close |
|---|---|---:|---:|
| DELPHIFX | BSE | 19.90% | 3.52% |
| DELPHIFX | NSE | 19.87% | 0.00% |
| MMLF | BSE | 19.35% | 0.00% |
| VIJSOLX | NSE | 10.00% | 0.07% |
| AARTISURF | NSE | 9.99% | 0.00% |
| AARTISURF | BSE | 9.99% | 0.19% |
| FLEXITUFF | NSE | 9.93% | 7.64% |
| BOROLTD | BSE | 9.68% | 6.76% |
| BOROLTD | NSE | 9.50% | 6.79% |
| BELRISE | BSE | 9.27% | 5.47% |

Top open to close:

| Symbol | Exchange | Close vs previous | Open to close |
|---|---|---:|---:|
| ASAHISONG | BSE | 4.99% | 10.42% |
| ANDHRAPAP | BSE | 0.54% | 9.17% |
| NTCIND | NSE | 0.87% | 7.76% |
| SALSTEEL | BSE | 4.97% | 7.66% |
| FLEXITUFF | NSE | 9.93% | 7.64% |
| TIGERLOGS | BSE | 8.91% | 7.36% |
| ZEELEARN | BSE | -0.16% | 7.18% |
| BOROLTD | NSE | 9.50% | 6.79% |
| BOROLTD | BSE | 9.68% | 6.76% |
| MAXHEALTH | NSE | 6.63% | 6.53% |

Not computed on this two-session tape: volume_surge, delivery_50, near_52w, bulk_5d, nifty_down, nifty_weak, sector_peer, announcements, results, news_events, market_cap, index_membership.


## Open-time signals

A gap of at least 1% is visible at the opening print. No price after that print is in the free tape, so nothing was filled and nothing is enabled. The later close is what happened. It is not the entry.

- BSOFT: gap 0.42%, gap flag False, later open-to-close -3.50%. Fill none. Auto trade False.
- MONEYVIEW: gap 0.00%, gap flag False, later open-to-close 1.65%. Fill none. Auto trade False.
- POONAWALLA: gap 0.29%, gap flag False, later open-to-close 0.88%. Fill none. Auto trade False.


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

- Nifty Bank: close 61575.9, prior close 61034.1, change 0.89%.
- Nifty IT: close 31941.05, prior close 31931.15, change 0.03%.
- Nifty FMCG: close 47708.1, prior close 46833.55, change 1.87%.
- Nifty Pharma: close 28098.4, prior close 28535.75, change -1.53%.
- Nifty 50: close 25291.1, prior close 25144.3, change 0.58%.


## Shadow, highest turnover

| Rank | Symbol | Exchange | Open | Close | ₹500 P&L | ₹25,000 P&L |
|---|---|---|---:|---:|---:|---:|
| 1 | KAYNES | NSE | 3087.0 | 2980.0 | None | -898.488 |
| 2 | HDFCBANK | NSE | 804.0 | 816.5 | None | 343.3844 |
| 3 | BELRISE | NSE | 223.0 | 235.09 | 23.3736 | 1308.9189 |
| 4 | BHARTIARTL | NSE | 2128.8 | 2153.5 | None | 230.3433 |
| 5 | SBIN | NSE | 1083.0 | 1090.5 | None | 128.6229 |
| 6 | ICICIBANK | NSE | 1585.7 | 1585.0 | None | -52.2251 |
| 7 | LAURUSLABS | NSE | 2430.0 | 2220.0 | None | -2140.5651 |
| 8 | NSE | BSE | 2000.0 | 2070.05 | None | 797.6584 |
| 9 | KALYANKJIL | NSE | 694.0 | 708.15 | None | 452.1404 |
| 10 | ITC | NSE | 285.0 | 295.1 | 9.59 | 834.3258 |

## Shadow, affordable at ₹500

| Rank | Symbol | Exchange | Open | Close | ₹500 P&L | ₹25,000 P&L |
|---|---|---|---:|---:|---:|---:|
| 1 | BELRISE | NSE | 223.0 | 235.09 | 23.3736 | 1308.9189 |
| 2 | ITC | NSE | 285.0 | 295.1 | 9.59 | 834.3258 |
| 3 | TMPV | NSE | 272.1 | 262.4 | -10.1679 | -925.2759 |
| 4 | ETERNAL | NSE | 364.5 | 371.1 | 5.9539 | 404.866 |
| 5 | SILVERBEES | NSE | 162.34 | 160.61 | -6.0394 | -308.0109 |
| 6 | V2RETAIL | NSE | 166.0 | 139.64 | -79.8758 | -3993.7876 |
| 7 | COALINDIA | NSE | 404.8 | 397.5 | -8.0031 | -488.1878 |
| 8 | PNB | NSE | 143.96 | 144.59 | 1.1303 | 65.1825 |
| 9 | KOTAKBANK | NSE | 490.5 | 494.2 | 2.8357 | 141.7844 |
| 10 | CUPID | NSE | 378.75 | 361.9 | -17.4979 | -1137.3663 |
