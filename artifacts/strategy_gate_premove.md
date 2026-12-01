# Pre-move gainers

Paper only. NSE cash names through 2021-12-31. Nothing from 2022 was loaded. No order was sent.

Rules tried 18. Passed 0. Deflated Sharpe trials 737.

Each rule is known at the previous close, except an announcement timestamped before 09:15, which may use that morning's open. The fill is the open. One rule sells that session's close and pays the intraday schedule. The other sells the next open and pays delivery costs, including DP. One name is bought, the highest turnover on the signal session. Size stays inside cash. The ₹500 and ₹25,000 books repeat those signals and are not extra trials. The gate is judged at ₹10,00,000. Deflated Sharpe counts these rules on top of the 719 trials already scored. The share of gainer days that opened at least 1% up is a description. Dated public events already in the catalogue are compared with gainer days and are not scored again.

Panel 2014-07-01 to 2021-12-31, 1835 sessions, 2349 names.

Liquid 5–20% gainer rows: 42222. Of those, 21630 opened at least 1% above the previous close (share 0.512).

Catalogued event entry sessions in 2016–2021: 30. Sessions with at least one liquid 5–20% gainer: 1452. Sessions in both: 27. Gainer rows whose symbol was on a mapped basket that entered that session: 5 of 42222.

Not scored:

- sector_momentum: Not scored. No point-in-time sector membership file is on this machine.
- corporate_action_calendar: Not scored. No dated corporate-action calendar is loaded. A price jump was not treated as a bonus or a split.
- same_open_gap: Not scored. The opening gap is known only at the opening print. Buying that same print is not a next-open entry.
- bse_panel: Not scored. A 2016 BSE bhavcopy request returned an HTML page. This study uses NSE EQ only.
- index_reconstitution: Not scored. No point-in-time Nifty or Sensex addition file is on this machine. The undated constituent lists were not used.

How often the feature was already true on a gainer day:

- delivery_spike: share of 5–20% gainers 0.026, share of other liquid names 0.026, ratio 1.030.
- volume_build: share of 5–20% gainers 0.273, share of other liquid names 0.185, ratio 1.473.
- bulk_5d: share of 5–20% gainers 0.038, share of other liquid names 0.021, ratio 1.844.
- announcement_any: share of 5–20% gainers 0.177, share of other liquid names 0.138, ratio 1.278.
- announcement_results: share of 5–20% gainers 0.032, share of other liquid names 0.015, ratio 2.174.
- announcement_board: share of 5–20% gainers 0.048, share of other liquid names 0.035, ratio 1.382.
- rs_prior: share of 5–20% gainers 0.525, share of other liquid names 0.445, ratio 1.181.
- rs_20: share of 5–20% gainers 0.492, share of other liquid names 0.448, ratio 1.096.
- prior_gap: share of 5–20% gainers 0.292, share of other liquid names 0.227, ratio 1.287.

Gate, one name per day:

- delivery_spike_close: FAIL. Trades 1477. Hit rate 0.419. Profit factor 0.846. Average trade at ₹10,00,000 ₹-788.935. At ₹500, 661 trades, hit rate 0.457, profit factor 0.901, average ₹-0.429 (816 signals did not fit). At ₹25,000, 1399 trades, hit rate 0.417, profit factor 0.840, average ₹-20.268 (78 signals did not fit). Share of entries that closed 5–20% up 0.026. Account net -0.950.
- delivery_spike_next_open: FAIL. Trades 1444. Hit rate 0.425. Profit factor 0.802. Average trade at ₹10,00,000 ₹-690.308. At ₹500, 32 trades, hit rate 0.031, profit factor 0.002, average ₹-15.966 (1444 signals did not fit). At ₹25,000, 673 trades, hit rate 0.376, profit factor 0.721, average ₹-37.302 (803 signals did not fit). Share of entries that closed 5–20% up 0.025. Account net -0.996.
- volume_build_close: FAIL. Trades 1471. Hit rate 0.396. Profit factor 0.595. Average trade at ₹10,00,000 ₹-716.441. At ₹500, 374 trades, hit rate 0.433, profit factor 0.748, average ₹-0.907 (1103 signals did not fit). At ₹25,000, 1233 trades, hit rate 0.401, profit factor 0.605, average ₹-21.122 (244 signals did not fit). Share of entries that closed 5–20% up 0.029. Account net -0.995.
- volume_build_next_open: FAIL. Trades 1352. Hit rate 0.380. Profit factor 0.578. Average trade at ₹10,00,000 ₹-739.542. At ₹500, 27 trades, hit rate 0.037, profit factor 0.008, average ₹-18.361 (1449 signals did not fit). At ₹25,000, 467 trades, hit rate 0.306, profit factor 0.465, average ₹-53.623 (1009 signals did not fit). Share of entries that closed 5–20% up 0.028. Account net -1.000.
- bulk_5d_close: FAIL. Trades 1375. Hit rate 0.388. Profit factor 0.545. Average trade at ₹10,00,000 ₹-754.100. At ₹500, 389 trades, hit rate 0.373, profit factor 0.636, average ₹-1.305 (1088 signals did not fit). At ₹25,000, 920 trades, hit rate 0.387, profit factor 0.555, average ₹-28.140 (557 signals did not fit). Share of entries that closed 5–20% up 0.040. Account net -0.999.
- bulk_5d_next_open: FAIL. Trades 965. Hit rate 0.389. Profit factor 0.623. Average trade at ₹10,00,000 ₹-1036.342. At ₹500, 30 trades, hit rate 0.100, profit factor 0.059, average ₹-17.170 (1446 signals did not fit). At ₹25,000, 419 trades, hit rate 0.313, profit factor 0.495, average ₹-59.762 (1057 signals did not fit). Share of entries that closed 5–20% up 0.029. Account net -1.000.
- announcement_any_close: FAIL. Trades 1457. Hit rate 0.393. Profit factor 0.680. Average trade at ₹10,00,000 ₹-749.216. At ₹500, 305 trades, hit rate 0.397, profit factor 0.584, average ₹-1.466 (1172 signals did not fit). At ₹25,000, 1085 trades, hit rate 0.405, profit factor 0.686, average ₹-24.844 (392 signals did not fit). Share of entries that closed 5–20% up 0.025. Account net -0.998.
- announcement_any_next_open: FAIL. Trades 1260. Hit rate 0.391. Profit factor 0.686. Average trade at ₹10,00,000 ₹-793.522. At ₹500, 31 trades, hit rate 0.000, profit factor 0.000, average ₹-16.062 (1445 signals did not fit). At ₹25,000, 590 trades, hit rate 0.325, profit factor 0.590, average ₹-42.487 (886 signals did not fit). Share of entries that closed 5–20% up 0.025. Account net -1.000.
- announcement_results_close: FAIL. Trades 1038. Hit rate 0.357. Profit factor 0.409. Average trade at ₹10,00,000 ₹-1000.099. At ₹500, 281 trades, hit rate 0.295, profit factor 0.444, average ₹-1.839 (919 signals did not fit). At ₹25,000, 677 trades, hit rate 0.340, profit factor 0.395, average ₹-38.315 (523 signals did not fit). Share of entries that closed 5–20% up 0.053. Account net -1.000.
- announcement_results_next_open: FAIL. Trades 636. Hit rate 0.341. Profit factor 0.470. Average trade at ₹10,00,000 ₹-1590.629. At ₹500, 29 trades, hit rate 0.069, profit factor 0.011, average ₹-17.733 (1169 signals did not fit). At ₹25,000, 322 trades, hit rate 0.273, profit factor 0.360, average ₹-78.614 (876 signals did not fit). Share of entries that closed 5–20% up 0.052. Account net -1.000.
- announcement_board_close: FAIL. Trades 1419. Hit rate 0.386. Profit factor 0.593. Average trade at ₹10,00,000 ₹-750.549. At ₹500, 263 trades, hit rate 0.361, profit factor 0.521, average ₹-1.712 (1213 signals did not fit). At ₹25,000, 970 trades, hit rate 0.374, profit factor 0.577, average ₹-27.283 (506 signals did not fit). Share of entries that closed 5–20% up 0.031. Account net -0.999.
- announcement_board_next_open: FAIL. Trades 1167. Hit rate 0.375. Profit factor 0.596. Average trade at ₹10,00,000 ₹-857.439. At ₹500, 30 trades, hit rate 0.033, profit factor 0.004, average ₹-17.016 (1445 signals did not fit). At ₹25,000, 486 trades, hit rate 0.296, profit factor 0.453, average ₹-51.632 (989 signals did not fit). Share of entries that closed 5–20% up 0.033. Account net -1.000.
- rs_prior_close: FAIL. Trades 1459. Hit rate 0.370. Profit factor 0.576. Average trade at ₹10,00,000 ₹-724.768. At ₹500, 220 trades, hit rate 0.350, profit factor 0.516, average ₹-1.695 (1257 signals did not fit). At ₹25,000, 1053 trades, hit rate 0.374, profit factor 0.582, average ₹-24.558 (424 signals did not fit). Share of entries that closed 5–20% up 0.025. Account net -0.997.
- rs_prior_next_open: FAIL. Trades 1008. Hit rate 0.328. Profit factor 0.577. Average trade at ₹10,00,000 ₹-992.088. At ₹500, 30 trades, hit rate 0.067, profit factor 0.048, average ₹-17.324 (1446 signals did not fit). At ₹25,000, 492 trades, hit rate 0.291, profit factor 0.490, average ₹-50.952 (984 signals did not fit). Share of entries that closed 5–20% up 0.018. Account net -1.000.
- rs_20_close: FAIL. Trades 1475. Hit rate 0.368. Profit factor 0.581. Average trade at ₹10,00,000 ₹-716.864. At ₹500, 355 trades, hit rate 0.389, profit factor 0.780, average ₹-0.791 (1122 signals did not fit). At ₹25,000, 1195 trades, hit rate 0.374, profit factor 0.602, average ₹-21.621 (282 signals did not fit). Share of entries that closed 5–20% up 0.026. Account net -0.996.
- rs_20_next_open: FAIL. Trades 926. Hit rate 0.337. Profit factor 0.544. Average trade at ₹10,00,000 ₹-1079.972. At ₹500, 32 trades, hit rate 0.062, profit factor 0.060, average ₹-15.624 (1444 signals did not fit). At ₹25,000, 465 trades, hit rate 0.286, profit factor 0.459, average ₹-53.852 (1011 signals did not fit). Share of entries that closed 5–20% up 0.013. Account net -1.000.
- prior_gap_close: FAIL. Trades 1270. Hit rate 0.361. Profit factor 0.459. Average trade at ₹10,00,000 ₹-817.027. At ₹500, 239 trades, hit rate 0.305, profit factor 0.433, average ₹-2.077 (1238 signals did not fit). At ₹25,000, 843 trades, hit rate 0.351, profit factor 0.465, average ₹-30.715 (634 signals did not fit). Share of entries that closed 5–20% up 0.024. Account net -0.999.
- prior_gap_next_open: FAIL. Trades 844. Hit rate 0.326. Profit factor 0.507. Average trade at ₹10,00,000 ₹-1184.933. At ₹500, 27 trades, hit rate 0.000, profit factor 0.000, average ₹-19.008 (1449 signals did not fit). At ₹25,000, 412 trades, hit rate 0.243, profit factor 0.408, average ₹-60.802 (1064 signals did not fit). Share of entries that closed 5–20% up 0.019. Account net -1.000.

Enabled: none.
