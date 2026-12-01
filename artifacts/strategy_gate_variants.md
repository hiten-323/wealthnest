# Variant search

Paper only. The window is 2016-01-01 through 2021-12-31. Nothing from 2022 was loaded.

Tried 69 variants. Passed 0.
Deflated Sharpe uses 113 trials. 7 + 9 + 3 + 18 + 4 + 3 scored searches, plus every variant in this grid. Blocked families are not in the count.

Blocked, and not counted as trials:

- intraday_tick: Not scored. No intraday tape is on this machine, so a tick-level same-day path was not invented. The same-session variants use the daily bar only.
- sector_filter: Not scored. FMCG, pharma, and IT filters need point-in-time membership. The current constituent lists are undated and were not used.
- gap_up_positive_news: Not scored. No news or announcement archive is on this machine. Gap-and-volume variants do not stand in for the news leg.
- post_results_drift: Not scored. No point-in-time results calendar is on this machine.
- mf_portfolio_additions: Not scored. No AMC portfolio workbook is on this machine.
- quality_large_mean_reversion: Not scored. Earnings, debt, and governance are not on this machine, so a quality flag was not filled in. The liquid mean-reversion variants are a different rule.
- index_inclusion_candidates: Not scored. No point-in-time index reconstitution file is on this machine. Today's membership list was not used.

Top 10 by deflated Sharpe probability, whether or not they passed:

1. combo_rs_beta_bulk_delivery: FAIL. Trades 41. Profit factor 1.785. Average trade ₹1322.010. Account net 0.425. At ₹500, trades 10. Deflated Sharpe 0.025. Walk-forward 17 windows, positive 0.941. Drawdown -0.045.
2. combo_rs_beta: FAIL. Trades 533. Profit factor 1.019. Average trade ₹32.566. Account net 0.336. At ₹500, trades 36. Deflated Sharpe 0.004. Walk-forward 17 windows, positive 0.647. Drawdown -0.101.
3. combo_rs_delivery_bulk: FAIL. Trades 184. Profit factor 1.026. Average trade ₹53.089. Account net 0.306. At ₹500, trades 29. Deflated Sharpe 0.003. Walk-forward 17 windows, positive 0.765. Drawdown -0.090.
4. combo_rs_high: FAIL. Trades 142. Profit factor 0.901. Average trade ₹-164.056. Account net 0.327. At ₹500, trades 8. Deflated Sharpe 0.001. Walk-forward 17 windows, positive 1.000. Drawdown -0.037.
5. rs_n5_h5_rising_beat_beat100bps: FAIL. Trades 355. Profit factor 0.978. Average trade ₹-48.469. Account net 0.189. At ₹500, trades 35. Deflated Sharpe 0.001. Walk-forward 17 windows, positive 0.647. Drawdown -0.105.
6. rs_n5_h5_minimum_green_or_beat_d60: FAIL. Trades 422. Profit factor 0.816. Average trade ₹-417.484. Account net 0.096. At ₹500, trades 34. Deflated Sharpe 0.001. Walk-forward 17 windows, positive 0.588. Drawdown -0.118.
7. rs_n5_h5_rising_green_or_beat_stop5pct: FAIL. Trades 499. Profit factor 0.852. Average trade ₹-273.838. Account net 0.113. At ₹500, trades 34. Deflated Sharpe 0.000. Walk-forward 17 windows, positive 0.765. Drawdown -0.111.
8. rs_n5_h1_rising_green_or_beat_hold1: FAIL. Trades 657. Profit factor 0.845. Average trade ₹-200.667. Account net 0.174. At ₹500, trades 33. Deflated Sharpe 0.000. Walk-forward 17 windows, positive 0.765. Drawdown -0.140.
9. rs_n5_h5_minimum_green_or_beat_d50: FAIL. Trades 368. Profit factor 0.671. Average trade ₹-781.246. Account net -0.030. At ₹500, trades 34. Deflated Sharpe 0.000. Walk-forward 17 windows, positive 0.529. Drawdown -0.134.
10. rs_n5_h5_rising_beat_beat50bps: FAIL. Trades 485. Profit factor 0.850. Average trade ₹-306.534. Account net 0.042. At ₹500, trades 35. Deflated Sharpe 7.07e-05. Walk-forward 17 windows, positive 0.588. Drawdown -0.140.

Near misses (30 or more trades, profit factor at least 1, average trade positive, and still a fail): combo_rs_delivery_bulk, combo_rs_beta, combo_rs_beta_bulk_delivery.

Enabled for the daily pilot: none.
