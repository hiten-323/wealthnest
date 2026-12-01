# Capital comparison

Simulated fills only. No figure below is a broker confirmation.

Window: 2025-06-01 to 2026-10-20, features warmed up from 2024-06-01.
Risk: 0.2500% of that session's equity, order notional cap 15%, whole shares.
Each session deploys the previous close. The census below is a separate flat book: full cash, no open position, one name at a time.

## ₹1,000 versus ₹500

- On the flat-book census, ₹1,000 authorises the same number of symbol-sessions and the same number of names as ₹500.
- Cash that can pay one share changes by 1747 symbol-sessions (10 names). Sessions inside the 15% order-notional cap change by 0. Sessions whose one-share risk fits the 0.25% budget change by 0.
- The event backtest at ₹1,000 has the same closed-trade count as ₹500, and realised cost drag does not move.
- The configured DP debit is ₹15.93 on each sell. Divided by starting capital, that is 3.186000% of ₹500 and 1.593000% of ₹1,000. That ratio is the tariff, not a fill.

## Event backtest

| Start ₹ | End ₹ | Net return | Trades | Costs ₹ | Cost drag / start | Unaffordable signals | One-share round trip ₹ | One-share round trip / equity |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 500 | 500.000000 | 0.000000 | 0 | 0.000000 | 0.000000 | 93 | 19.091235 | 0.038182 |
| 1000 | 1000.000000 | 0.000000 | 0 | 0.000000 | 0.000000 | 93 | 19.091235 | 0.019091 |
| 2000 | 2000.000000 | 0.000000 | 0 | 0.000000 | 0.000000 | 93 | 19.091235 | 0.009546 |
| 5000 | 4980.992549 | -0.003801 | 1 | 16.339957 | 0.003268 | 92 | 19.091235 | 0.003824 |
| 10000 | 9921.752370 | -0.007825 | 4 | 66.759789 | 0.006676 | 89 | 19.091235 | 0.001912 |
| 25000 | 24516.685892 | -0.018850 | 13 | 244.261887 | 0.009770 | 31 | 19.091235 | 0.000769 |
| 50000 | 48676.516414 | -0.025799 | 20 | 418.885897 | 0.008378 | 17 | 19.091235 | 0.000386 |
| 100000 | 97167.452304 | -0.027528 | 28 | 744.847955 | 0.007448 | 1 | 19.091235 | 0.000193 |
| 250000 | 243412.005799 | -0.025485 | 28 | 1281.304165 | 0.005125 | 0 | 19.091235 | 0.000077 |
| 500000 | 487305.366718 | -0.024522 | 28 | 2187.034011 | 0.004374 | 0 | 19.091235 | 0.000039 |
| 1000000 | 974750.389223 | -0.024363 | 28 | 3984.718515 | 0.003985 | 0 | 19.091235 | 0.000019 |

None of the tested capitals finished above its starting equity. No level between these points was estimated.

## Flat-book census

A symbol-session counts when that name has a close and a positive ATR. Authorised means every risk check, including liquidity, passed for at least one share.

| Capital ₹ | Symbol-sessions | Close ≤ cash | Inside notional cap | One share fits risk | Authorised sessions | Names with close ≤ cash | Names authorised |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 500 | 17200 | 3691 | 0 | 0 | 0 | 11 | 0 |
| 1000 | 17200 | 5438 | 0 | 0 | 0 | 21 | 0 |
| 10000 | 17200 | 16405 | 9552 | 3598 | 3598 | 48 | 15 |
| 100000 | 17200 | 17200 | 17091 | 15068 | 15068 | 50 | 47 |
| 1000000 | 17200 | 17200 | 17200 | 17200 | 17200 | 50 | 50 |

Names the ₹500 census authorised at least once: none.
Names the ₹1000 census authorised at least once: none.
