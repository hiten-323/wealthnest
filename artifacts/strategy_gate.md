# Strategy gate

Generated 2026-10-20T00:02:52.756042+05:30.

A candidate may place a paper order only if it cleared the pre-registered gate on the validation window and on the walk-forward slices of that same window. The gate was judged at ₹10,00,000 so the result is about edge after costs, not about the ₹75 order cap on a ₹500 account. Capital levels are a cost check. They are not extra trials.

Configurations tried: 7. The deflated Sharpe uses that trial count for every candidate.

Validation is 2016-01-01 through 2021-12-31. Development, including 2008-09, was not an input to the gate. The untouched test starts 2022-01-01 and is printed only for a candidate that already passed. Nothing here is a guarantee of future profit.

## What passed

No candidate passed. Every tested strategy is disabled. The default state is cash: the paper desk does not force a trade.

## Candidates

### positive_quarter_drift

Results filing only when the point-in-time quarter already shows positive net profit and positive revenue growth. This is not a surprise versus an analyst consensus; no consensus feed is wired.

Entry signals in the validation window: 826.
Gate: FAIL. Reasons: validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, deflated_sharpe_below_95pct.
Validation at ₹10,00,000, costs included, idle cash earning the liquid-fund yield where that yield exists: net 0.155383, trades 235, profit factor 0.905678, expectancy per trade -66.991580, max drawdown -0.020822, ending equity 1155382.923350, costs 25413.155270.
Same window, Nifty price index 1.227363, liquid-fund yield 0.175199. The strategy figure is the combined book. Pure cash, with no yield, would be zero.
Deflated Sharpe probability 0.024510 over 7 trials. Walk-forward windows 17, positive fraction 0.647059.
Calendar 2020 is inside validation, not a separate trial: net 0.022916, trades 68, max drawdown -0.009903.
Smallest tested capital with validation ending equity above the start: ₹500. That alone is not a gate pass. A book that never trades can still rise because idle cash earns the fund yield.

| Start (INR) | End (INR) | Net | Trades | Costs (INR) | Max drawdown |
|---:|---:|---:|---:|---:|---:|
| 500.0 | 587.599720 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 1000.0 | 1175.199439 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 10000.0 | 10026.068342 | 0.002607 | 100 | 1668.718540 | -0.103777 |
| 100000.0 | 112281.630312 | 0.122816 | 235 | 5695.691189 | -0.022556 |
| 1000000.0 | 1155382.923350 | 0.155383 | 235 | 25413.155270 | -0.020822 |

### material_order

Order-win filing only when the stated order value is at least 5% of point-in-time trailing revenue. Missing revenue or a missing order value does not trade.

Entry signals in the validation window: 0.
Gate: FAIL. Reasons: validation_trades_below_30, validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, deflated_sharpe_below_95pct.
Validation at ₹10,00,000, costs included, idle cash earning the liquid-fund yield where that yield exists: net 0.175199, trades 0, profit factor —, expectancy per trade —, max drawdown 0.000000, ending equity 1175199.439041, costs 0.000000.
Same window, Nifty price index 1.227363, liquid-fund yield 0.175199. The strategy figure is the combined book. Pure cash, with no yield, would be zero.
Deflated Sharpe probability 0.000969 over 7 trials. Walk-forward windows 17, positive fraction 0.941176.
Calendar 2020 is inside validation, not a separate trial: net 0.019155, trades 0, max drawdown 0.000000.
Smallest tested capital with validation ending equity above the start: ₹500. That alone is not a gate pass. A book that never trades can still rise because idle cash earns the fund yield.

| Start (INR) | End (INR) | Net | Trades | Costs (INR) | Max drawdown |
|---:|---:|---:|---:|---:|---:|
| 500.0 | 587.599720 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 1000.0 | 1175.199439 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 10000.0 | 11751.994390 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 100000.0 | 117519.943904 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 1000000.0 | 1175199.439041 | 0.175199 | 0 | 0.000000 | 0.000000 |

### rs_uptrend

Close above the 200-day average, 20-day above 50-day, positive 60-day slope, positive 60-day relative strength versus the Nifty, liquidity floor, and a strong_up or weak_up regime only.

Entry signals in the validation window: 62256.
Gate: FAIL. Reasons: validation_profit_factor_not_above_1_3, walk_forward_positive_fraction_below_60pct, deflated_sharpe_below_95pct.
Validation at ₹10,00,000, costs included, idle cash earning the liquid-fund yield where that yield exists: net 0.179854, trades 504, profit factor 1.042409, expectancy per trade 38.140626, max drawdown -0.041664, ending equity 1179854.253143, costs 49510.643994.
Same window, Nifty price index 1.227363, liquid-fund yield 0.175199. The strategy figure is the combined book. Pure cash, with no yield, would be zero.
Deflated Sharpe probability 0.097959 over 7 trials. Walk-forward windows 17, positive fraction 0.470588.
Calendar 2020 is inside validation, not a separate trial: net 0.073099, trades 58, max drawdown -0.010436.
Smallest tested capital with validation ending equity above the start: ₹500. That alone is not a gate pass. A book that never trades can still rise because idle cash earns the fund yield.

| Start (INR) | End (INR) | Net | Trades | Costs (INR) | Max drawdown |
|---:|---:|---:|---:|---:|---:|
| 500.0 | 587.599720 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 1000.0 | 1175.199439 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 10000.0 | 9051.287938 | -0.094871 | 168 | 2774.681263 | -0.108639 |
| 100000.0 | 111473.885221 | 0.114739 | 504 | 11774.920968 | -0.055174 |
| 1000000.0 | 1179854.253143 | 0.179854 | 504 | 49510.643994 | -0.041664 |

### trend_regime

Close above the 200-day average with a positive 60-day slope, liquidity floor, and the benchmark outside weak_down and high_vol. Relative strength is not required.

Entry signals in the validation window: 96485.
Gate: FAIL. Reasons: validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, walk_forward_positive_fraction_below_60pct, deflated_sharpe_below_95pct.
Validation at ₹10,00,000, costs included, idle cash earning the liquid-fund yield where that yield exists: net 0.057209, trades 839, profit factor 0.835483, expectancy per trade -114.035657, max drawdown -0.060868, ending equity 1057208.869364, costs 76390.022671.
Same window, Nifty price index 1.227363, liquid-fund yield 0.175199. The strategy figure is the combined book. Pure cash, with no yield, would be zero.
Deflated Sharpe probability 0.001613 over 7 trials. Walk-forward windows 17, positive fraction 0.529412.
Calendar 2020 is inside validation, not a separate trial: net 0.065571, trades 81, max drawdown -0.018253.
Smallest tested capital with validation ending equity above the start: ₹500. That alone is not a gate pass. A book that never trades can still rise because idle cash earns the fund yield.

| Start (INR) | End (INR) | Net | Trades | Costs (INR) | Max drawdown |
|---:|---:|---:|---:|---:|---:|
| 500.0 | 587.599720 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 1000.0 | 1175.199439 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 10000.0 | 9067.245201 | -0.093275 | 160 | 2645.759726 | -0.111425 |
| 100000.0 | 91963.845504 | -0.080362 | 754 | 17004.698828 | -0.104272 |
| 1000000.0 | 1057208.869364 | 0.057209 | 839 | 76390.022671 | -0.060868 |

### low_vol_quality

Close above the 200-day average, 20-day realised volatility under 0.25, point-in-time net profit positive, liquidity floor, benchmark outside weak_down and high_vol.

Entry signals in the validation window: 17053.
Gate: FAIL. Reasons: validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, walk_forward_positive_fraction_below_60pct, deflated_sharpe_below_95pct.
Validation at ₹10,00,000, costs included, idle cash earning the liquid-fund yield where that yield exists: net 0.157176, trades 501, profit factor 0.966538, expectancy per trade -23.175410, max drawdown -0.065093, ending equity 1157175.604296, costs 62740.889865.
Same window, Nifty price index 1.227363, liquid-fund yield 0.175199. The strategy figure is the combined book. Pure cash, with no yield, would be zero.
Deflated Sharpe probability 0.046882 over 7 trials. Walk-forward windows 17, positive fraction 0.588235.
Calendar 2020 is inside validation, not a separate trial: net 0.025662, trades 113, max drawdown -0.021013.
Smallest tested capital with validation ending equity above the start: ₹500. That alone is not a gate pass. A book that never trades can still rise because idle cash earns the fund yield.

| Start (INR) | End (INR) | Net | Trades | Costs (INR) | Max drawdown |
|---:|---:|---:|---:|---:|---:|
| 500.0 | 587.599720 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 1000.0 | 1175.199439 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 10000.0 | 9721.295889 | -0.027870 | 104 | 1745.252243 | -0.108077 |
| 100000.0 | 106727.618321 | 0.067276 | 508 | 12799.370680 | -0.087947 |
| 1000000.0 | 1157175.604296 | 0.157176 | 501 | 62740.889865 | -0.065093 |

### buyback_uptrend

Buyback filing, close above the 200-day average, liquidity floor, strong_up or weak_up regime.

Entry signals in the validation window: 151.
Gate: FAIL. Reasons: validation_profit_factor_not_above_1_3, deflated_sharpe_below_95pct.
Validation at ₹10,00,000, costs included, idle cash earning the liquid-fund yield where that yield exists: net 0.178812, trades 86, profit factor 1.124327, expectancy per trade 105.134066, max drawdown -0.011213, ending equity 1178812.275784, costs 11232.721447.
Same window, Nifty price index 1.227363, liquid-fund yield 0.175199. The strategy figure is the combined book. Pure cash, with no yield, would be zero.
Deflated Sharpe probability 0.107619 over 7 trials. Walk-forward windows 17, positive fraction 0.882353.
Calendar 2020 is inside validation, not a separate trial: net 0.029438, trades 9, max drawdown -0.003312.
Smallest tested capital with validation ending equity above the start: ₹500. That alone is not a gate pass. A book that never trades can still rise because idle cash earns the fund yield.

| Start (INR) | End (INR) | Net | Trades | Costs (INR) | Max drawdown |
|---:|---:|---:|---:|---:|---:|
| 500.0 | 587.599720 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 1000.0 | 1175.199439 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 10000.0 | 10768.425921 | 0.076843 | 53 | 891.838177 | -0.017035 |
| 100000.0 | 116331.754130 | 0.163318 | 82 | 2200.950066 | -0.011360 |
| 1000000.0 | 1178812.275784 | 0.178812 | 86 | 11232.721447 | -0.011213 |

### dividend_uptrend

Dividend filing, close above the 200-day average, liquidity floor, strong_up or weak_up regime.

Entry signals in the validation window: 1003.
Gate: FAIL. Reasons: validation_profit_factor_not_above_1_3, validation_expectancy_not_positive, walk_forward_positive_fraction_below_60pct, deflated_sharpe_below_95pct.
Validation at ₹10,00,000, costs included, idle cash earning the liquid-fund yield where that yield exists: net 0.037533, trades 339, profit factor 0.640100, expectancy per trade -342.918318, max drawdown -0.034517, ending equity 1037532.785684, costs 37710.099893.
Same window, Nifty price index 1.227363, liquid-fund yield 0.175199. The strategy figure is the combined book. Pure cash, with no yield, would be zero.
Deflated Sharpe probability 0.000007 over 7 trials. Walk-forward windows 17, positive fraction 0.588235.
Calendar 2020 is inside validation, not a separate trial: net 0.009737, trades 48, max drawdown -0.019546.
Smallest tested capital with validation ending equity above the start: ₹500. That alone is not a gate pass. A book that never trades can still rise because idle cash earns the fund yield.

| Start (INR) | End (INR) | Net | Trades | Costs (INR) | Max drawdown |
|---:|---:|---:|---:|---:|---:|
| 500.0 | 587.599720 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 1000.0 | 1175.199439 | 0.175199 | 0 | 0.000000 | 0.000000 |
| 10000.0 | 9091.221155 | -0.090878 | 127 | 2118.393170 | -0.107694 |
| 100000.0 | 96679.048987 | -0.033210 | 343 | 8438.930033 | -0.073914 |
| 1000000.0 | 1037532.785684 | 0.037533 | 339 | 37710.099893 | -0.034517 |

## Untouched test

No candidate passed, so no strategy test-period result is published.

## Idle cash and the index

On the validation window the liquid-fund yield was positive and its drawdown was milder than or equal to the Nifty price index.

Validation liquid-fund yield 0.175199 from 2016-01-01 to 2021-12-31, max drawdown 0.000000, sessions 1482.
Validation Nifty price index 1.227363 from 2016-01-04 to 2021-12-31, max drawdown -0.384399, close 7791.299805 to 17354.050781.
Choice, from validation only: liquid_fund.
These test-window figures were computed after the validation choice. They did not select it.
Test-window liquid_fund: net 0.151098, 2022-01-03 to 2025-09-30, sessions 926, max drawdown 0.000000.
Test-window nifty_price_index: net 0.298612, 2022-01-03 to 2026-10-19, sessions 1184, max drawdown -0.164659.
Nifty price index 2008-01-01 to 2009-12-31: net -0.153523, max drawdown -0.598559. This did not choose the baseline.
Nifty price index 2020: net 0.147691, max drawdown -0.384399. Liquid-fund yield 2020: net 0.019155, max drawdown 0.000000.
No LIQUIDBEES dividend is on the Yahoo tape before 2013-01-31, so no 2008-09 yield is reported.

## Coverage

Current Nifty 200 constituents from data/universe/ind_nifty200list.csv. Not a point-in-time membership history. Survivorship remains.
Yahoo Finance daily bars, auto_adjust False. Split jumps remain in the open/high/low/close used for signals.
Constituents 200. Price frames missing: none. Symbols with at least one historical close more than 1% away from Yahoo's adjusted close: 171.
Nifty series 2007-09-17 to 2026-10-19, 4683 sessions, last close 22888.949219. Price index. Yahoo reports no dividend adjustment on this series.
LIQUIDBEES 2009-01-02 to 2026-10-19, last close 999.989990. The yield is the cash dividend divided by the previous close. A ₹500 account cannot buy one unit while the unit price is near ₹1,000. The study credits a fractional yield, which is not the same as holding a whole unit. Dividends 153 rows, sum ₹526.980419, 2013-01-31 to 2025-09-30.
NIFTYBEES 2009-01-02 to 2026-10-19, last close 261.200012, Yahoo dividend rows 0.
Exchange description and attachment blurb. PDFs were not parsed for this search. A buyback or dividend that is only inside a PDF is absent.
Order-win descriptions in the cached tape: 92. Descriptions with a rupee amount parsed from the blurb: 21. Of those, 18 had no point-in-time statement on the fill date, 1 had no four-quarter revenue, and 1 was under 5% of trailing revenue. One cleared that 5% test: BDL, fill date 2020-05-07, order value ₹2933300000, ratio 0.116. On 2020-05-06 BDL closed at 110.925003, below its 200-day average of 140.186250, and its 20-day average traded value was 28907503.84, under the 50000000 floor. No entry was opened.
Announcement files 200, rows 86111, unparsed timestamps 0. Counts by classified type: {'general_update': 26043, 'regulatory': 9243, 'analyst_meet': 14236, 'results': 6356, 'dividend': 3240, 'board_outcome': 2111, 'press_release': 9400, 'shareholder_meeting': 3017, 'cfo_change': 284, 'newspaper': 1549, 'credit_rating': 978, 'presentation': 1685, 'board_change': 1833, 'acquisition': 3015, 'clarification': 908, 'insolvency': 151, 'ceo_change': 476, 'trading_window': 289, 'auditor_change': 551, 'buyback': 435, 'order_win': 92, 'split': 46, 'pledge': 18, 'subsidiary_notice': 19, 'bonus': 129, 'auditor_resignation': 7}.
Point-in-time statements loaded: {'statements': 2026, 'first_published': '2018-05-25T11:16:58+05:30', 'last_published': '2021-11-27T13:41:36+05:30', 'symbols': 156, 'with_revenue': 2026, 'with_debt': 0, 'with_cash_flow': 261, 'loaded': True}.
Not used. The earlier BSE announcement call returned HTTP 403. No BSE rows were added.
Positive-quarter drift is a positive point-in-time profit and positive revenue growth. It is not a surprise versus an analyst consensus. No consensus feed is wired.

None. A passing gate is a historical measurement on this sample, not a promise of future profit.
