# EMA 7/21

Paper only. Daily bars through 2021-12-31. Nothing from 2022 was loaded.

Tried 2. Passed 0. Deflated Sharpe trials 719.

EMA 7 crossing above EMA 21 is known at that close. The buy is the next open. The sell is the next open after EMA 7 crosses back below EMA 21. At most two positions are open, and at most two new buys happen in a session. The name with the higher prior-close turnover is taken first. Size stays inside cash. The intraday-cost row uses the square-off schedule on this daily hold. It is not a 5-minute test.

Not scored:

- ema_7_21_bse_only: Not scored. A 2016 BSE bhavcopy request returned an HTML page, not prices. No point-in-time BSE-only panel for 2016–2021 is on this machine.
- ema_7_21_5min: Not scored. No free 5-minute bars. Kite Connect historical candles are ₹500 a month and were not subscribed.

Gate:

- ema_7_21_nse_delivery: FAIL. Trades 137. Profit factor 0.705. Average trade ₹-3953.759. Account net -0.759.
- ema_7_21_nse_intraday_costs: FAIL. Trades 137. Profit factor 0.746. Average trade ₹-3473.214. Account net -0.717.

Enabled: none.
