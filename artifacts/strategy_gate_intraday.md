# Intraday square-off rescore

Paper only. Same-day exit. Window through 2021-12-31. Nothing from 2022 was loaded.

Tried 118. Passed 0. Deflated Sharpe trials 717.

Each rule enters at the open and is out by that session's close. Quantity is the most whole shares whose buy outlay fits in cash. There is no margin multiplier and no F&O. Brokerage in this schedule is ₹0, the non-statutory rate already configured for this book. STT is 0.025% on the sell only. Stamp is 0.003% on the buy. There is no DP charge. The earlier delivery-cost trials stay in the deflated Sharpe count.

Rules:

- intraday_geo_defence: FAIL. Trades 44. Profit factor 1.129. Average trade ₹198.978. Account net 0.376.
- intraday_oil_down_users: FAIL. Trades 5. Profit factor 1.924. Average trade ₹2042.051. Account net 0.382. Sample is too small for the 30-trade gate.
- intraday_covid_travel: FAIL. Trades 6. Profit factor 1.458. Average trade ₹3989.700. Account net 0.396. Sample is too small for the 30-trade gate.

Enabled: none.

Failed rules: 118.
