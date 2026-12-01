# Round 2

Generated 2026-10-20T09:07:00.038638+05:30.

The original seven were scored again with the same hurdles and the same trial count. The nine new ideas have a separate trial count, declared before the run. The fallback is not part of either count.

The allocation book keeps a holding when that instrument is still the first listed target with a bar. Residual cash below the price of one more unit does not close it, and a session with no bar for the listed targets does not force a sale. A held ETF with no print that session is marked at its previous close. CONSUMBEES has no Yahoo bar on 149 Nifty sessions inside its own span. NIFTYBEES has no Yahoo bar on 2025-10-24. That day's NSE UDiFF bhavcopy close was 291.04 and was not substituted. An earlier pass sold and rebought the same ETF whenever residual cash could not buy another unit. Those figures were discarded. The original seven and the five stock ideas were not rerun.

## What was fixed

Official EQ bhavcopy close divided by NSE split and bonus factors with an ex-date after that session, compared with the Yahoo close. A median gap near zero means the Yahoo close is already that split- and bonus-adjusted series. Those factors were not applied a second time.

Corporate-action files produced 1384 split or bonus factors.

- 2006-01-02: compared 76, median absolute gap 0.000000, share above 1% 0.276316, share above 5% 0.223684.
- 2008-10-10: compared 107, median absolute gap 0.000000, share above 1% 0.233645, share above 5% 0.140187.
- 2012-07-02: compared 129, median absolute gap 0.000000, share above 1% 0.170543, share above 5% 0.124031.
- 2016-01-04: compared 132, median absolute gap 0.000000, share above 1% 0.136364, share above 5% 0.113636.
- 2017-09-06: compared 141, median absolute gap 0.000000, share above 1% 0.120567, share above 5% 0.106383.
- 2018-09-03: compared 151, median absolute gap 0.000000, share above 1% 0.099338, share above 5% 0.086093.
- 2020-03-23: compared 156, median absolute gap 0.000000, share above 1% 0.083333, share above 5% 0.064103.

ETF sessions whose Yahoo OHLC was off the surrounding scale were replaced with that day's NSE bhavcopy OHLC. The bhavcopy close was on the same scale as the surrounding bars. No other ETF bar was changed.

- BANKBEES.NS 2019-12-19: Yahoo close 32.951000, bhavcopy close 329.510000.
- BANKBEES.NS 2019-12-20: Yahoo close 33.091000, bhavcopy close 330.910000.
- PSUBNKBEES.NS 2019-12-19: Yahoo close 2.772000, bhavcopy close 27.720000.
- PSUBNKBEES.NS 2019-12-20: Yahoo close 2.830000, bhavcopy close 28.300000.
- GOLDBEES.NS 2019-12-19: Yahoo close 0.335500, bhavcopy close 33.550000.
- GOLDBEES.NS 2019-12-20: Yahoo close 0.336500, bhavcopy close 33.650000.
- SETFGOLD.NS 2022-01-06: Yahoo close 0.423500, bhavcopy close 42.350000.
- SETFGOLD.NS 2022-01-07: Yahoo close 0.421500, bhavcopy close 42.150000.
- NIFTYBEES.NS 2019-12-19: Yahoo close 13.020000, bhavcopy close 130.200000.
- NIFTYBEES.NS 2019-12-20: Yahoo close 13.034000, bhavcopy close 130.340000.

The earliest archived Nifty 200 constituent file captured here is after the validation window opens, and there is no continuous file back to 2006. The seven-candidate rerun still uses the current Nifty 200 list. Survivorship remains.
Earliest archived Nifty 200 capture: 2017-11-13, names 201, overlap with the current list 114.

Nifty 50 TRI rows 6792, 1999-06-30 to 2026-10-19, field TotalReturnsIndex.

Financial statements after the merge: 7848. XBRL kept 2026. Legacy HTML added 5822. First published 2007-02-05T20:27:00+05:30.

## Original seven, before and after

Before is the saved gate from the prior run. After uses the same rules. Prices were not adjusted a second time, because the bhavcopy check shows the Yahoo close already matches the NSE factor for the median name. A change in an event or quality candidate comes from the added statements.

Passed this time: none.

### positive_quarter_drift

Results filing only when the point-in-time quarter already shows positive net profit and positive revenue growth. This is not a surprise versus an analyst consensus; no consensus feed is wired.

Before: signals 826, net 0.155383, trades 235, profit factor 0.905678, expectancy -66.991580, max drawdown -0.020822, deflated Sharpe probability 0.024510, walk-forward positive fraction 0.647059.
After: signals 2493, gate FAIL (validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, deflated_sharpe_below_95pct). Net 0.065434, trades 655, profit factor 0.813137, expectancy -130.427379, max drawdown -0.052849, ending 1065434.143505, costs 64509.424676, deflated Sharpe probability 0.000481, walk-forward positive fraction 0.705882.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 9016.113322, trades 150, costs 2486.908246, max drawdown -0.107737.
- ₹100000.0: ending 96694.317428, trades 656, costs 15283.776997, max drawdown -0.091613.
- ₹1000000.0: ending 1065434.143505, trades 655, costs 64509.424676, max drawdown -0.052849.

### material_order

Order-win filing only when the stated order value is at least 5% of point-in-time trailing revenue. Missing revenue or a missing order value does not trade.

Before: signals 0, net 0.175199, trades 0, profit factor n/a, expectancy n/a, max drawdown 0.000000, deflated Sharpe probability 0.000969, walk-forward positive fraction 0.941176.
After: signals 2, gate FAIL (validation_trades_below_30, validation_profit_factor_not_above_1_3, deflated_sharpe_below_95pct). Net 0.179850, trades 2, profit factor n/a, expectancy 2244.251512, max drawdown -0.003232, ending 1179849.935231, costs 243.402340, deflated Sharpe probability 0.281189, walk-forward positive fraction 0.941176.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 11766.662105, trades 1, costs 16.934068, max drawdown -0.004505.
- ₹100000.0: ending 117946.026286, trades 2, costs 52.597432, max drawdown -0.003343.
- ₹1000000.0: ending 1179849.935231, trades 2, costs 243.402340, max drawdown -0.003232.

### rs_uptrend

Close above the 200-day average, 20-day above 50-day, positive 60-day slope, positive 60-day relative strength versus the Nifty, liquidity floor, and a strong_up or weak_up regime only.

Before: signals 62256, net 0.179854, trades 504, profit factor 1.042409, expectancy 38.140626, max drawdown -0.041664, deflated Sharpe probability 0.097959, walk-forward positive fraction 0.470588.
After: signals 62256, gate FAIL (validation_profit_factor_not_above_1_3, walk_forward_positive_fraction_below_60pct, deflated_sharpe_below_95pct). Net 0.179854, trades 504, profit factor 1.042409, expectancy 38.140626, max drawdown -0.041664, ending 1179854.253143, costs 49510.643994, deflated Sharpe probability 0.097959, walk-forward positive fraction 0.470588.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 9051.287938, trades 168, costs 2774.681263, max drawdown -0.108639.
- ₹100000.0: ending 111473.885221, trades 504, costs 11774.920968, max drawdown -0.055174.
- ₹1000000.0: ending 1179854.253143, trades 504, costs 49510.643994, max drawdown -0.041664.

### trend_regime

Close above the 200-day average with a positive 60-day slope, liquidity floor, and the benchmark outside weak_down and high_vol. Relative strength is not required.

Before: signals 96485, net 0.057209, trades 839, profit factor 0.835483, expectancy -114.035657, max drawdown -0.060868, deflated Sharpe probability 0.001613, walk-forward positive fraction 0.529412.
After: signals 96485, gate FAIL (validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, walk_forward_positive_fraction_below_60pct, deflated_sharpe_below_95pct). Net 0.057209, trades 839, profit factor 0.835483, expectancy -114.035657, max drawdown -0.060868, ending 1057208.869364, costs 76390.022671, deflated Sharpe probability 0.001613, walk-forward positive fraction 0.529412.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 9067.245201, trades 160, costs 2645.759726, max drawdown -0.111425.
- ₹100000.0: ending 91963.845504, trades 754, costs 17004.698828, max drawdown -0.104272.
- ₹1000000.0: ending 1057208.869364, trades 839, costs 76390.022671, max drawdown -0.060868.

### low_vol_quality

Close above the 200-day average, 20-day realised volatility under 0.25, point-in-time net profit positive, liquidity floor, benchmark outside weak_down and high_vol.

Before: signals 17053, net 0.157176, trades 501, profit factor 0.966538, expectancy -23.175410, max drawdown -0.065093, deflated Sharpe probability 0.046882, walk-forward positive fraction 0.588235.
After: signals 38174, gate FAIL (validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, deflated_sharpe_below_95pct). Net 0.063367, trades 933, profit factor 0.850337, expectancy -92.999770, max drawdown -0.096078, ending 1063367.108416, costs 109836.368789, deflated Sharpe probability 0.001500, walk-forward positive fraction 0.647059.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 9154.177029, trades 141, costs 2362.456048, max drawdown -0.108793.
- ₹100000.0: ending 95815.123992, trades 679, costs 16878.553511, max drawdown -0.105264.
- ₹1000000.0: ending 1063367.108416, trades 933, costs 109836.368789, max drawdown -0.096078.

### buyback_uptrend

Buyback filing, close above the 200-day average, liquidity floor, strong_up or weak_up regime.

Before: signals 151, net 0.178812, trades 86, profit factor 1.124327, expectancy 105.134066, max drawdown -0.011213, deflated Sharpe probability 0.107619, walk-forward positive fraction 0.882353.
After: signals 151, gate FAIL (validation_profit_factor_not_above_1_3, deflated_sharpe_below_95pct). Net 0.178812, trades 86, profit factor 1.124327, expectancy 105.134066, max drawdown -0.011213, ending 1178812.275784, costs 11232.721447, deflated Sharpe probability 0.107619, walk-forward positive fraction 0.882353.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 10768.425921, trades 53, costs 891.838177, max drawdown -0.017035.
- ₹100000.0: ending 116331.754130, trades 82, costs 2200.950066, max drawdown -0.011360.
- ₹1000000.0: ending 1178812.275784, trades 86, costs 11232.721447, max drawdown -0.011213.

### dividend_uptrend

Dividend filing, close above the 200-day average, liquidity floor, strong_up or weak_up regime.

Before: signals 1003, net 0.037533, trades 339, profit factor 0.640100, expectancy -342.918318, max drawdown -0.034517, deflated Sharpe probability 0.000007, walk-forward positive fraction 0.588235.
After: signals 1003, gate FAIL (validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, walk_forward_positive_fraction_below_60pct, deflated_sharpe_below_95pct). Net 0.037533, trades 339, profit factor 0.640100, expectancy -342.918318, max drawdown -0.034517, ending 1037532.785684, costs 37710.099893, deflated Sharpe probability 0.000007, walk-forward positive fraction 0.588235.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 9091.221155, trades 127, costs 2118.393170, max drawdown -0.107694.
- ₹100000.0: ending 96679.048987, trades 343, costs 8438.930033, max drawdown -0.073914.
- ₹1000000.0: ending 1037532.785684, trades 339, costs 37710.099893, max drawdown -0.034517.


## New ideas

Trials: 9. Ids: sector_rotation_rs, nifty_trend_timing, dual_momentum, pullback_mean_reversion, high_52w_breakout, quality_momentum_monthly, results_gap_continuation, promoter_buying, etf_small_capital.

Passed: none.

### sector_rotation_rs

Once a month, if the previous Nifty close is above its 200-day average, hold the sector ETF with the highest 60-day return provided that return is positive. Otherwise hold the liquid ETF. The menu is BANKBEES, PSUBNKBEES, CONSUMBEES, and ITBEES, and a name is eligible only once it has 60 sessions.

After: signals 42, gate FAIL (validation_drawdown_worse_than_25pct, walk_forward_positive_fraction_below_60pct, deflated_sharpe_below_95pct). Net 0.194972, trades 41, profit factor 1.326386, expectancy 7837.064535, max drawdown -0.473025, ending 1192732.205683, costs 99118.723683, deflated Sharpe probability 0.110867, walk-forward positive fraction 0.588235.

- ₹500.0: ending 207.663694, trades 28, costs 467.503563, max drawdown -0.706206.
- ₹1000.0: ending 556.305930, trades 36, costs 635.165177, max drawdown -0.667220.
- ₹10000.0: ending 11225.413189, trades 41, costs 1599.833183, max drawdown -0.491705.
- ₹100000.0: ending 118682.890130, trades 41, costs 10466.197576, max drawdown -0.474470.
- ₹1000000.0: ending 1192732.205683, trades 41, costs 99118.723683, max drawdown -0.473025.

### nifty_trend_timing

Hold NIFTYBEES when the previous Nifty close is above its 200-day average, and the liquid ETF otherwise. Switch only when that state changes. This is the same rule as the fallback allocator and is still one of the nine trials.

After: signals 52, gate FAIL (validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, deflated_sharpe_below_95pct). Net 0.608260, trades 51, profit factor 0.876864, expectancy -836.192236, max drawdown -0.218970, ending 1605245.234925, costs 114534.632554, deflated Sharpe probability 0.406288, walk-forward positive fraction 0.764706.

- ₹500.0: ending 199.733246, trades 25, costs 413.327549, max drawdown -0.747717.
- ₹1000.0: ending 1031.893836, trades 26, costs 460.307229, max drawdown -0.367591.
- ₹10000.0: ending 14759.873422, trades 51, costs 1879.201081, max drawdown -0.248057.
- ₹100000.0: ending 159348.726794, trades 51, costs 12122.669046, max drawdown -0.221432.
- ₹1000000.0: ending 1605245.234925, trades 51, costs 114534.632554, max drawdown -0.218970.

### dual_momentum

Once a month, compare the 12-month return skipping the most recent month for NIFTYBEES and GOLDBEES. Hold the higher one when it is positive and above the liquid-fund return over the same span, if that liquid return is available. Otherwise hold the liquid ETF.

After: signals 11, gate FAIL (validation_trades_below_30, deflated_sharpe_below_95pct). Net 0.988913, trades 10, profit factor 4.719249, expectancy 70468.535020, max drawdown -0.195008, ending 1985185.203681, costs 29512.241229, deflated Sharpe probability 0.602323, walk-forward positive fraction 0.647059.

- ₹500.0: ending 778.285827, trades 8, costs 137.781669, max drawdown -0.247452.
- ₹1000.0: ending 1722.780025, trades 10, costs 185.936493, max drawdown -0.202455.
- ₹10000.0: ending 19583.218145, trades 10, costs 446.519462, max drawdown -0.195490.
- ₹100000.0: ending 198268.331382, trades 10, costs 3089.437675, max drawdown -0.195017.
- ₹1000000.0: ending 1985185.203681, trades 10, costs 29512.241229, max drawdown -0.195008.

### pullback_mean_reversion

Buy the next open when the previous close is above the 200-day average, the 50-day average is above the 200-day, the close is at least 3% below the 20-day average, liquidity clears the existing floor, and the previous regime is strong_up or weak_up. Exits are the existing preservation exits.

After: signals 12121, gate FAIL (validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, walk_forward_positive_fraction_below_60pct, deflated_sharpe_below_95pct). Net 0.111929, trades 1377, profit factor 0.922234, expectancy -31.275527, max drawdown -0.047115, ending 1111929.468875, costs 132970.801743, deflated Sharpe probability 0.004437, walk-forward positive fraction 0.470588.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 9084.952857, trades 140, costs 2312.721794, max drawdown -0.107258.
- ₹100000.0: ending 93771.551965, trades 1229, costs 28112.347413, max drawdown -0.102791.
- ₹1000000.0: ending 1111929.468875, trades 1377, costs 132970.801743, max drawdown -0.047115.

### high_52w_breakout

Buy the next open when the previous close is at or above the highest close of the prior 252 sessions, above the 200-day average, liquid, and the regime is strong_up or weak_up. Exits are the existing preservation exits.

After: signals 9543, gate FAIL (validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, walk_forward_positive_fraction_below_60pct, deflated_sharpe_below_95pct). Net 0.130351, trades 357, profit factor 0.946253, expectancy -67.327734, max drawdown -0.045913, ending 1130350.729226, costs 41246.922432, deflated Sharpe probability 0.017437, walk-forward positive fraction 0.588235.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 9157.352228, trades 187, costs 3114.400353, max drawdown -0.109032.
- ₹100000.0: ending 109469.254939, trades 353, costs 8807.175007, max drawdown -0.048527.
- ₹1000000.0: ending 1130350.729226, trades 357, costs 41246.922432, max drawdown -0.045913.

### quality_momentum_monthly

On the first session of the month, enter up to three names with positive point-in-time net profit, a close above the 200-day average, and the highest 12-month return skipping the most recent month. The position cap stays at three. Exits are the existing preservation exits, including the 15-session time stop.

After: signals 216, gate FAIL (validation_profit_factor_not_above_1_3, deflated_sharpe_below_95pct). Net 0.185030, trades 193, profit factor 1.068586, expectancy 57.389189, max drawdown -0.012543, ending 1184199.302452, costs 17041.398972, deflated Sharpe probability 0.106548, walk-forward positive fraction 0.882353.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 10252.615566, trades 82, costs 1351.778991, max drawdown -0.025256.
- ₹100000.0: ending 115780.795047, trades 190, costs 4264.620736, max drawdown -0.013410.
- ₹1000000.0: ending 1184199.302452, trades 193, costs 17041.398972, max drawdown -0.012543.

### results_gap_continuation

After a results filing, buy that session's open when it gaps up at least 1% and less than 10% versus the previous close, point-in-time net profit and revenue growth are positive, and the previous regime is not weak_down or high_vol. The fill is the same open that defines the gap. Exits are the existing preservation exits.

After: signals 630, gate FAIL (validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, deflated_sharpe_below_95pct). Net 0.136647, trades 182, profit factor 0.812431, expectancy -160.550070, max drawdown -0.019093, ending 1136646.948972, costs 17383.579799, deflated Sharpe probability 0.004260, walk-forward positive fraction 0.823529.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 9452.658552, trades 121, costs 2000.150316, max drawdown -0.073880.
- ₹100000.0: ending 111394.865954, trades 180, costs 4178.519258, max drawdown -0.017304.
- ₹1000000.0: ending 1136646.948972, trades 182, costs 17383.579799, max drawdown -0.019093.

### promoter_buying

Buy the next open after a blurb that says a promoter, insider, or acquirer bought and does not also say sale, pledge, or disposal. The previous close must be above the 200-day average, with the liquidity floor and an uptrend regime. Annual shareholding notices are not buys. Exits are the existing preservation exits.

After: signals 61, gate FAIL (deflated_sharpe_below_95pct). Net 0.198530, trades 42, profit factor 1.739572, expectancy 581.370071, max drawdown -0.006939, ending 1198529.885851, costs 4871.820908, deflated Sharpe probability 0.349403, walk-forward positive fraction 0.823529.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 11523.755589, trades 28, costs 468.874979, max drawdown -0.010655.
- ₹100000.0: ending 119104.702135, trades 42, costs 1070.319018, max drawdown -0.006753.
- ₹1000000.0: ending 1198529.885851, trades 42, costs 4871.820908, max drawdown -0.006939.

### etf_small_capital

Once a month, rank NIFTYBEES, GOLDBEES, SETFGOLD, ITBEES, PSUBNKBEES, PHARMABEES, and CONSUMBEES by 60-day return and hold the strongest positive one that one unit of cash can buy. Otherwise hold the liquid ETF when one unit fits, else cash.

After: signals 66, gate FAIL (validation_drawdown_worse_than_25pct, deflated_sharpe_below_95pct). Net 0.443811, trades 46, profit factor 1.702267, expectancy 13349.469242, max drawdown -0.594918, ending 1418405.194216, costs 92625.223683, deflated Sharpe probability 0.189783, walk-forward positive fraction 0.647059.

- ₹500.0: ending 1.969847, trades 28, costs 462.127448, max drawdown -0.996665.
- ₹1000.0: ending 189.588720, trades 45, costs 768.896310, max drawdown -0.877324.
- ₹10000.0: ending 12974.367993, trades 46, costs 1612.125145, max drawdown -0.612726.
- ₹100000.0: ending 140734.370036, trades 46, costs 9885.234183, max drawdown -0.596523.
- ₹1000000.0: ending 1418405.194216, trades 46, costs 92625.223683, max drawdown -0.594918.


## Fallback

Previous session Nifty close above the 200-day average: hold whole NIFTYBEES units. Otherwise hold whole LIQUIDBEES units. Switch only when that state changes. Residual cash that cannot buy one unit stays cash. A mutual-fund liquid SIP can hold that residual; this study does not invent an SIP return.

Owner instruction. It is the default allocator when the stock gate enables nothing. It was not chosen by comparing it with the candidates.

Same hurdles, counted as one pre-registered rule rather than as a searched trial: FAIL. Reasons: validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, deflated_sharpe_below_95pct.

Validation at ₹10,00,000: net 0.608260, trades 51, profit factor 0.876864, max drawdown -0.218970, ending equity 1605245.234925, costs 114534.632554.

ETF trades were charged the equity-delivery schedule, including 0.1% STT on each side and ₹15.93 DP on each sell. That is harsher than an ETF-specific STT.

### Tradeable ETF path

NIFTYBEES and LIQUIDBEES history in this cache starts in 2009. The 2007 Nifty path below has no ETF and no costs. The post-2021 portion is the pre-registered rule's path, not a selection input.

- ₹500: ending 197.891677, net -0.604217, max drawdown -0.860902, trades 48, costs 804.844898, open None qty 0, residual cash 197.891677.
- ₹1000: ending 668.938637, net -0.331061, max drawdown -0.661529, trades 86, costs 1528.960536, open None qty 0, residual cash 668.938637.
- ₹1000000: ending 2665706.282240, net 1.665706, max drawdown -0.277786, trades 139, costs 541531.153553, open LIQUIDBEES.NS qty 2665, residual cash 732.958265.

### Index-point path from 2007-09-17, no costs

Nifty price-index points when the previous close is above the 200-day average, otherwise the observed liquid-fund yield, otherwise unchanged cash. No ETF, no costs, no whole-unit constraint.

Sessions 4683, net 2.617306, max drawdown -0.197409, ending 3617305.786532.

### Nifty 50 TRI

Validation net 1.350322, max drawdown -0.382654, from 2016-01-01 to 2021-12-31.
From 2007-09-17 net 5.377532, max drawdown -0.594952.

### Fresh ₹500 and ₹1,000 at the last close

This is a new account, not the compounded backtest. The price is the last close, not a fill.

- ₹500: target LIQUIDBEES.NS at last close 999.989990, quantity 0, residual cash 500.000000. Nifty close 22888.949219, 200-day average 24174.482998, above it False. LIQUIDBEES last close 999.989990, units this account could buy 0.
- ₹1000: target LIQUIDBEES.NS at last close 999.989990, quantity 0, residual cash 1000.000000. Nifty close 22888.949219, 200-day average 24174.482998, above it False. LIQUIDBEES last close 999.989990, units this account could buy 0.

## What paid data would still have to cover

- Point-in-time Nifty 200 and Nifty 500 membership from 2006 through the first archived constituent file. Vendor: NSE Indices historical constituent service, CMIE Prowess, Capitaline, or Bloomberg. Cost: A public price was not retrieved in this run.
- Security renames, so a corporate action under an old symbol adjusts the current symbol. Vendor: CMIE Prowess, Capitaline, or Bloomberg security master. Cost: A public price was not retrieved in this run.
- Balance-sheet debt and cash-flow history. Legacy HTML pages parsed here have revenue, net profit, and EPS only. Vendor: CMIE Prowess, Capitaline, or Bloomberg. Cost: A public price was not retrieved in this run.
- NIFTYBEES cash distributions. The index TRI was retrieved; the ETF dividend file has no rows. Vendor: The AMC distribution history, or CMIE Prowess / Bloomberg. Cost: A public price was not retrieved in this run.
- BSE corporate announcements. Vendor: BSE, if the public endpoint accepts the caller, or a paid filing vendor. Cost: A public price was not retrieved in this run.

Nothing in this report is a guarantee of future profit.
