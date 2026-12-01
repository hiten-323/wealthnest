# Daily cash-equity paper book

Session 2026-10-26. Decision: NO_TRADE.
No live order was sent. The trading buffer stays in the broker. The direct-plan switch did not run.

Profitable is not a guarantee. A name that fails any filter is NO TRADE. The shadow columns are the rupee result of buying one share and selling it at the same close, after statutory costs and slippage. They are not a forecast.

## Filters

- signal_combination_did_not_clear_gate
- confirming_signals_missing:promoter_or_institution,delivery_spike,trend,quality_value,liquidity,surveillance_clear
- dp_exceeds_daily_loss_limit
- expected_net_edge_not_established

## Gate

The daily rule needs promoter or institutional buying, a delivery spike, trend, the quality screen, liquidity, and a clear surveillance flag together. The nearest stored rules are confluence minima of 4, 5, and 6. None of those passed, and the stock gate enables nothing.

| Rule | Passed | Trades | Win rate | Profit factor | Average trade ₹ |
|---|---|---:|---:|---:|---:|
| confluence_min_4 | False | 403 | 0.3846 | 0.5264 | -547.2447 |
| confluence_min_5 | False | 5 | 0.4000 | 1.1806 | 245.5674 |
| confluence_min_6 | False | 0 | — | — | — |

## Tape

- NSE: rows 3686, status 200, error none, url https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261026_F_0000.csv.zip
- BSE: rows 5170, status 200, error none, url https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_20261026_F_0000.CSV
- File names 8856. Normal delivery series 5215. Surveillance series 1019. Other series 2622.
- Names at or under the ₹500 notional cap: 1528.
- Unchanged-close results for the affordable shadow are all negative: True.

## Overnight cash sweep

Variant: trading_buffer. Works for the 09:15 open: False.
Booked net gain, the number that enters the paper result:
- ₹500: ₹0.00 per day
- ₹25000: ₹0.00 per day
Observed NAV accrual is NOT_APPLIED and applied_to_paper_pnl is False.
Backtest rupees per calendar day after stamp duty and exit load, not booked:
- ₹500: ₹0.063212 per day on HDFC Overnight Fund - Growth Option - Direct Plan (119110)
- ₹25000: ₹3.160587 per day on HDFC Overnight Fund - Growth Option - Direct Plan (119110)
Quantum Liquid Direct (103734), same window, graded exit load, also not booked:
- ₹500: ₹0.052894 per day
- ₹25000: ₹2.644707 per day
Latest published gap on or before the paper session, not booked:
- ₹500: ₹0.052873 per day from 2026-10-25 NAV 4109.697 to 2026-10-26 NAV 4110.3371
- ₹25000: ₹2.643645 per day from 2026-10-25 NAV 4109.697 to 2026-10-26 NAV 4110.3371
Scheme 119110 HDFC Overnight Fund - Growth Option - Direct Plan. Exit load NIL. Paper only. No live order.

## Market-independent setups

Signals use only the close already printed. The fill is the next session's open. The best stock on a down day is labelled unachievable and was not gated. A setup that failed is not a paper order.

- relative_strength_down_days: FAIL. Failed: profit factor was not above 1.3, the average trade did not make money, the deflated Sharpe probability was below 95%. 405 trades, profit factor 0.570, net 0.090.
- low_beta_catalyst: FAIL. Failed: profit factor was not above 1.3, the average trade did not make money, the deflated Sharpe probability was below 95%. 445 trades, profit factor 0.435, net 0.104.
- sector_rotation: not scored. No point-in-time membership file for FMCG, pharma, or IT. The current Nifty constituent lists are undated and were not used. Nifty FMCG, Pharma, IT, and Nifty50 USD closes were read and were not turned into a stock list.
- high_while_index_weak: FAIL. Failed: profit factor was not above 1.3, the average trade did not make money, the deflated Sharpe probability was below 95%. 160 trades, profit factor 0.818, net 0.341.

Upper bound `UNACHIEVABLE_IN_HINDSIGHT`: not a setup and not a pass. Down days 664. Mean best same-day gross return 0.10321811472076463. The winning name is known only after the close.

A failed or blocked setup is not an order. Enabled for the pilot: none.

## Variant search

Tried 69. Passed 0. Deflated Sharpe trials 113.
Enabled: none.
Near misses: combo_rs_delivery_bulk, combo_rs_beta, combo_rs_beta_bulk_delivery.

1. combo_rs_beta_bulk_delivery: FAIL. Trades 41. Profit factor 1.785. Average trade ₹1322.010. Account net 0.425. At ₹500, trades 10.
2. combo_rs_beta: FAIL. Trades 533. Profit factor 1.019. Average trade ₹32.566. Account net 0.336. At ₹500, trades 36.
3. combo_rs_delivery_bulk: FAIL. Trades 184. Profit factor 1.026. Average trade ₹53.089. Account net 0.306. At ₹500, trades 29.
4. combo_rs_high: FAIL. Trades 142. Profit factor 0.901. Average trade ₹-164.056. Account net 0.327. At ₹500, trades 8.
5. rs_n5_h5_rising_beat_beat100bps: FAIL. Trades 355. Profit factor 0.978. Average trade ₹-48.469. Account net 0.189. At ₹500, trades 35.
6. rs_n5_h5_minimum_green_or_beat_d60: FAIL. Trades 422. Profit factor 0.816. Average trade ₹-417.484. Account net 0.096. At ₹500, trades 34.
7. rs_n5_h5_rising_green_or_beat_stop5pct: FAIL. Trades 499. Profit factor 0.852. Average trade ₹-273.838. Account net 0.113. At ₹500, trades 34.
8. rs_n5_h1_rising_green_or_beat_hold1: FAIL. Trades 657. Profit factor 0.845. Average trade ₹-200.667. Account net 0.174. At ₹500, trades 33.
9. rs_n5_h5_minimum_green_or_beat_d50: FAIL. Trades 368. Profit factor 0.671. Average trade ₹-781.246. Account net -0.030. At ₹500, trades 34.
10. rs_n5_h5_rising_beat_beat50bps: FAIL. Trades 485. Profit factor 0.850. Average trade ₹-306.534. Account net 0.042. At ₹500, trades 35.

## Defence events

Tried 60. Passed 2. Enabled: defence_escalation_h4, defence_escalation_h8.

- defence_escalation_h1: FAIL. Trades 42. Profit factor 1.256. Average trade ₹412.096. Account net 0.385.
- defence_escalation_h4: PASS. Trades 39. Profit factor 11.072. Average trade ₹8135.563. Account net 0.720.
- defence_escalation_h5: FAIL. Trades 39. Profit factor 10.417. Average trade ₹8109.284. Account net 0.715.
- defence_escalation_h8: PASS. Trades 38. Profit factor 28.332. Average trade ₹11460.119. Account net 0.845.
- defence_escalation_h10: FAIL. Trades 37. Profit factor 8.917. Average trade ₹7259.856. Account net 0.650.
- defence_escalation_h20: FAIL. Trades 36. Profit factor 13.840. Average trade ₹13682.200. Account net 0.886.
- defence_budget_h1: FAIL. Trades 48. Profit factor 0.303. Average trade ₹-2376.259. Account net 0.237.
- defence_budget_h5: FAIL. Trades 48. Profit factor 0.869. Average trade ₹-412.828. Account net 0.337.
- defence_budget_h10: FAIL. Trades 49. Profit factor 0.468. Average trade ₹-2633.085. Account net 0.205.
- defence_budget_h20: FAIL. Trades 49. Profit factor 0.926. Average trade ₹-506.513. Account net 0.314.
- defence_basket_rs_h1: FAIL. Trades 1308. Profit factor 0.723. Average trade ₹-344.003. Account net -0.211.
- defence_basket_rs_h5: FAIL. Trades 995. Profit factor 0.781. Average trade ₹-410.023. Account net -0.263.
- defence_basket_rs_h10: FAIL. Trades 740. Profit factor 1.034. Average trade ₹84.844. Account net 0.172.
- defence_basket_rs_h20: FAIL. Trades 678. Profit factor 1.015. Average trade ₹40.290. Account net 0.115.

Headline review: checked. Flags 0. Auto trade: False.

Event tags: checked. Confirming signal: False. Auto trade: False.
No passed category matched a headline. Other tags stay in the shadow log for review.

## Uplift catalysts

Tried 16. Passed 0. Blocked for lack of data: 30. Enabled: none.
No uplift catalyst passed. Failed catalysts stay in the shadow ranking and are not an order.
Paper order from this library: False.

- high_breakout: FAIL. Trades 159. Profit factor 0.654. Average trade ₹-3273.490. Account net -0.315.
- volume_delivery: FAIL. Trades 77. Profit factor 0.486. Average trade ₹-6470.629. Account net -0.208.
- rs_rank: FAIL. Trades 29. Profit factor 1.815. Average trade ₹15451.802. Account net 0.835. Sample is too small for the 30-trade gate.
- ma_reclaim: FAIL. Trades 31. Profit factor 6.755. Average trade ₹35508.895. Account net 1.579.
- bulk_buyer: FAIL. Trades 5. Profit factor 0.002. Average trade ₹-13812.042. Account net 0.283. Sample is too small for the 30-trade gate.

## Shadow, highest turnover

| Rank | Symbol | Exchange | Close | Turnover ₹ | ₹500 qty | ₹500 unchanged | ₹25,000 qty | ₹25,000 unchanged |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | INFY | NSE | 1166.0000 | 29565391161.1500 | 0 | — | 0 | -20.1565 |
| 2 | APOLLO | NSE | 410.9000 | 21688139472.7500 | 0 | -17.4194 | 0 | -17.4194 |
| 3 | MRPL | NSE | 182.6100 | 20418951688.5000 | 0 | -16.5919 | 0 | -16.5919 |
| 4 | PCJEWELLER | NSE | 16.5100 | 19771827590.1600 | 0 | -15.9898 | 0 | -15.9898 |
| 5 | SSWL | NSE | 532.2500 | 18499956892.7500 | 0 | — | 0 | -17.8593 |
| 6 | NETWEB | NSE | 4286.0000 | 16198772593.5000 | 0 | — | 0 | -31.4659 |
| 7 | HDFCBANK | NSE | 688.0500 | 16175807088.2500 | 0 | — | 0 | -18.4241 |
| 8 | KOTAKBANK | NSE | 440.7500 | 14347190177.1500 | 0 | -17.5276 | 0 | -17.5276 |
| 9 | BSE | NSE | 3359.0000 | 14156200030.8000 | 0 | — | 0 | -28.1057 |
| 10 | ATHERENERG | NSE | 1575.0000 | 13722610488.4000 | 0 | — | 0 | -21.6391 |

## Shadow, affordable at ₹500

| Rank | Symbol | Exchange | Close | Turnover ₹ | ₹500 qty | ₹500 unchanged | ₹25,000 qty | ₹25,000 unchanged |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | PCJEWELLER | NSE | 16.5100 | 19771827590.1600 | 0 | -15.9898 | 0 | -15.9898 |
| 2 | IDEA | NSE | 11.9500 | 5781356763.8300 | 0 | -15.9733 | 0 | -15.9733 |
| 3 | TTML | NSE | 41.5300 | 5439171746.5800 | 0 | -16.0805 | 0 | -16.0805 |
| 4 | SUZLON | NSE | 37.1200 | 2947001964.1000 | 0 | -16.0646 | 0 | -16.0646 |
| 5 | UJJIVANSFB | NSE | 55.0000 | 2065562558.2900 | 0 | -16.1294 | 0 | -16.1294 |
| 6 | IDFCFIRSTB | NSE | 71.7400 | 1919022346.4100 | 0 | -16.1900 | 0 | -16.1900 |
| 7 | BHARATCOAL | NSE | 31.0200 | 1862863635.7200 | 0 | -16.0424 | 0 | -16.0424 |
| 8 | MONEYVIEW | NSE | 51.1500 | 1635859404.2500 | 0 | -16.1154 | 0 | -16.1154 |
| 9 | SAGILITY | NSE | 44.5000 | 1509987434.8100 | 0 | -16.0913 | 0 | -16.0913 |
| 10 | YESBANK | NSE | 15.8600 | 1425049354.3700 | 0 | -15.9875 | 0 | -15.9875 |

The ₹25,000 column is an illustration. It is not a funded order.
