# Round 3

Generated 2026-10-20T09:49:02.506298+05:30.

Trials declared before the run: 3. Ids: promoter_open_market, dual_momentum_tri, dual_momentum_broad. Materiality was fixed at 0.001 of point-in-time market cap. The untouched test starts 2022-01-01 and was used: False.

## Insider tape

PIT rows in the current Nifty 200: 131948. Feed starts 2015-11-19T19:55:00+05:30. XBRL files read 1504, failed 7, JSON-only rows 1069.
SAST Reg 29 rows in the current Nifty 200: 2460. PDFs accepted 11, rejected 37.
Disclosures that named a market buy but had no usable holding percent, so no market cap: 1369. Qualified before the price filter: 511. Entries after the existing uptrend and liquidity filter: 103.

## Promoter open-market

### promoter_open_market

Buy the next open after an NSE PIT or SAST disclosure, read from the exchange table and from XBRL when the feed links one, of an open-market equity buy by a promoter, promoter group, director, or KMP, when the disclosed value is at least 0.10% of point-in-time market cap. Market cap is post-deal shares divided by the disclosed holding percent, times the previous raw close. Exits are the existing preservation exits.

Gate FAIL (deflated_sharpe_below_95pct). Signals 56. Net 0.194449, trades 38, profit factor 1.700129, expectancy 496.328398, max drawdown -0.005577, ending 1194449.426850, costs 4098.815754, deflated Sharpe probability 0.665313, walk-forward positive fraction 0.941176.

- ₹500.0: ending 587.599720, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹1000.0: ending 1175.199439, trades 0, costs 0.000000, max drawdown 0.000000.
- ₹10000.0: ending 11467.749391, trades 21, costs 351.900488, max drawdown -0.009175.
- ₹100000.0: ending 118602.759835, trades 37, costs 904.706470, max drawdown -0.005852.
- ₹1000000.0: ending 1194449.426850, trades 38, costs 4098.815754, max drawdown -0.005577.


## Dual momentum

### dual_momentum_tri

Once a month, hold the stronger of the Nifty 50 total-return index and GOLDBEES when its 12-month return, skipping the latest month, is positive and above the liquid-fund return over that span. Otherwise hold the liquid yield. An asset is eligible only once it has 252 sessions. Switches pay the equity-delivery cost schedule on the notional.

Gate FAIL (validation_trades_below_30, deflated_sharpe_below_95pct). Signals 11. Net 1.041389, trades 8, profit factor 5.489287, expectancy 85373.509658, max drawdown -0.202410, ending 2041388.699419, costs 25237.670972, deflated Sharpe probability 0.834635, walk-forward positive fraction 0.647059.

- ₹500.0: ending 822.764938, trades 8, costs 138.674784, max drawdown -0.246039.
- ₹1000.0: ending 1843.558302, trades 8, costs 151.230560, max drawdown -0.210622.
- ₹10000.0: ending 20217.838852, trades 8, costs 377.234528, max drawdown -0.203159.
- ₹100000.0: ending 203960.644358, trades 8, costs 2637.274205, max drawdown -0.202477.
- ₹1000000.0: ending 2041388.699419, trades 8, costs 25237.670972, max drawdown -0.202410.

2007 through 2021-12-31, not used to enable: net 3.143992, trades 22, max drawdown -0.423310, ending 4143992.172611, costs 88454.832397.

### dual_momentum_broad

The same monthly rule on a wider menu: Nifty 50 TRI, Nifty Next 50 TRI, Nifty Midcap 150 TRI, GOLDBEES, and one international ETF chosen as the pre-registered ticker whose history starts earliest. A sleeve with no downloaded series is absent. Otherwise the liquid yield.

Gate FAIL (validation_trades_below_30, validation_drawdown_worse_than_25pct, deflated_sharpe_below_95pct). Signals 23. Net 0.874123, trades 22, profit factor 1.787582, expectancy 23506.050748, max drawdown -0.398651, ending 1959606.139010, costs 55789.901296, deflated Sharpe probability 0.606803, walk-forward positive fraction 0.764706.

- ₹500.0: ending 353.553858, trades 22, costs 368.985897, max drawdown -0.640152.
- ₹1000.0: ending 1333.670208, trades 22, costs 396.710217, max drawdown -0.445330.
- ₹10000.0: ending 18975.764522, trades 22, costs 895.747975, max drawdown -0.402334.
- ₹100000.0: ending 195396.707657, trades 22, costs 5886.125549, max drawdown -0.398979.
- ₹1000000.0: ending 1959606.139010, trades 22, costs 55789.901296, max drawdown -0.398651.

2007 through 2021-12-31, not used to enable: net 1.566248, trades 45, max drawdown -0.509559, ending 2566247.931177, costs 129402.705150.


## Direct mutual funds

Previous Nifty close above its 200-day average selects the direct index fund chosen below. Otherwise the direct liquid fund chosen below. A new contribution deals at the next published NAV. A switch sells at that NAV and buys the other fund at the following published NAV.

No exit load was charged. The AMFI NAV file does not state one, and a scheme information document was not parsed.

Index scheme {'code': 119063, 'label': 'HDFC Nifty 50 Index Fund Direct Plan Growth', 'first': '2013-01-01', 'last': '2021-12-31', 'start_nav': 51.3793, 'end_nav': 162.49, 'growth_through_validation_end': 3.1625576837364466}. Liquid scheme {'code': 103734, 'label': 'Quantum Liquid Fund Direct Plan Growth', 'first': '2013-01-01', 'last': '2021-12-31', 'start_nav': 16.2643, 'end_nav': 28.4619, 'growth_through_validation_end': 1.749961572277934}.

Schemes not used: [{'code': 119091, 'label': 'HDFC Liquid Fund Direct Plan Growth', 'reason': 'nav_growth_outside_1.2_to_5', 'growth': 183.0755724651754, 'start_nav': 22.6564, 'end_nav': 4147.8334}].

- lump_500: contributed 500.000000, ending 1037.472710, profit 537.472710, wealth drawdown -0.224429, time-weighted return 1.074945, time-weighted drawdown -0.224429, switches 73, costs 0.032867, held index, index units 6.384840, liquid units 0.000000.
- lump_1000: contributed 1000.000000, ending 2074.945421, profit 1074.945421, wealth drawdown -0.224429, time-weighted return 1.074945, time-weighted drawdown -0.224429, switches 73, costs 0.065734, held index, index units 12.769681, liquid units 0.000000.
- monthly_sip_500: contributed 54000.000000, ending 87380.847492, profit 33380.847492, wealth drawdown -0.138923, time-weighted return 1.035150, time-weighted drawdown -0.224582, switches 74, costs 2.890078, held index, index units 537.761385, liquid units 0.000000.
- monthly_sip_1000: contributed 108000.000000, ending 174761.694984, profit 66761.694984, wealth drawdown -0.138923, time-weighted return 1.035150, time-weighted drawdown -0.224582, switches 74, costs 5.780157, held index, index units 1075.522771, liquid units 0.000000.
- daily_sip_500: contributed 1107500.000000, ending 1941397.143766, profit 833897.143766, wealth drawdown -0.089986, time-weighted return 1.297179, time-weighted drawdown -0.159404, switches 83, costs 63.934983, held index, index units 11944.717483, liquid units 0.000000.
- daily_sip_1000: contributed 2215000.000000, ending 3882794.287532, profit 1667794.287532, wealth drawdown -0.089986, time-weighted return 1.297179, time-weighted drawdown -0.159404, switches 83, costs 127.869967, held index, index units 23889.434965, liquid units 0.000000.

### New deposit at the last NAV on or before the last Nifty session

Target liquid scheme 103734 Quantum Liquid Fund Direct Plan Growth NAV 37.935100 on 2026-10-19. Nifty close 22888.949219, 200-day average 24174.482998. Holding at the last published NAV on or before the last Nifty session. Not a test-window return.
- ₹500: units 13.179746, residual cash 0.000000.
- ₹1000: units 26.359493, residual cash 0.000000.

Nothing in this report is a guarantee of future profit.

A 2014 PIT request and a 2014 SAST Reg 29 request each returned HTTP 200 and 0 rows. The scored files are 2015 through 2021. Of the 37 rejected SAST PDFs, 33 had no extractable text, 3 did not contain the open-market phrase, and 1 did not contain the disclosed share count. Seven XBRL links returned HTTP 404 and were not replaced with the JSON row. The sleeve book is a notional account: it charges the equity-delivery schedule, including the ₹15.93 DP assumption, on the whole book. The direct-plan account is the small-account version of the fallback. Its time-weighted return links each day's portfolio change after that day's contribution is removed. Cash waiting for the next NAV earns nothing. The current Nifty 200 list is still the universe, so the promoter book has survivorship bias.
