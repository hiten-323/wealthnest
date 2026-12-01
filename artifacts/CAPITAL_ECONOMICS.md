# Capital economics at ₹500

Retrieved broker cards are listed in `artifacts/REGULATORY_RESEARCH.md` (22 October 2026). The calculator is `setu.research.capital_economics.assess`. It does not place an order and it does not change the research-gate cost schedule.

LIVE TRADING NOT ECONOMICALLY JUSTIFIED — CONTINUE PAPER TRADING OR ACCUMULATE ADDITIONAL CAPITAL.

## Rules already on the book

Preservation limits, fixed before this calculation: 0.25% equity risk, 1% daily loss, 15% maximum order notional. On ₹500 those are ₹1.25, ₹5.00, and ₹75.

One share priced above ₹75 fails the notional cap. One share priced above ₹500 fails the cash check. The risk budget of ₹1.25 is smaller than a one-share loss on any stop wider than ₹1.25, which is the usual case.

The earlier Nifty 50 event book (`artifacts/capital_comparison.md`) placed 0 trades at ₹500. Sessions inside the 15% notional cap: 0. Median one-share round trip on the names that were scored: ₹19.091235, which is 3.8182% of ₹500 and about 15 times the ₹1.25 risk budget. Those are measured figures, not rerun here.

## Published delivery tariffs, one share

Round trip on NSE delivery. The ₹75 price is the notional cap, used as a rule test, not a market print. The ₹500 price is one share equal to the whole deposit, which the notional cap already blocks. DP is the sell-side depository charge and does not shrink when the quantity is 1.

| Broker | Round trip at ₹75 | of which DP | Round trip at ₹500 | DP above the ₹5 daily-loss limit |
|---|---:|---:|---:|---|
| Zerodha | 15.5069 | 15.34 | 16.4524 | yes |
| Upstox | 70.9669 | 23.60 | 71.9124 | yes |
| Angel One | 35.5669 | 23.60 | 36.5124 | yes |
| Dhan | 14.9169 | 14.75 | 15.8624 | yes |

Angel One’s brokerage at both of these notionals is the ₹5 minimum (0.1% of ₹75 is ₹0.075, so the minimum binds). Upstox charges ₹20 brokerage on each side before GST. Zerodha and Dhan charge no delivery brokerage. Every card’s DP charge alone is larger than the ₹5 daily-loss limit and larger than the ₹1.25 risk budget. A sell that does nothing else still breaks the loss limit.

Kite Connect market data is ₹500 per app per month, equal to the whole deposit. The free Personal plan excludes historical and real-time data. This run did not subscribe to either. Upstox, Angel One, and Dhan were not called. Dhan’s docs page describes the trading API as free; that does not remove STT, stamp, or DP.

## What would have to be true

A live ₹500 equity book would need a liquid share at or under ₹75, a stop distance inside ₹1.25, and a round trip cheaper than the edge. None of the four published cards produces a round trip under ₹1.25 at the ₹75 cap. The measured book found no session that cleared the notional cap. Penny stocks were not used to force a lower price.

The direct-plan paper book can hold a fractional liquid-fund unit. That path is paper, not a live equity order, and it is not a claim that the equity book has become economic.
