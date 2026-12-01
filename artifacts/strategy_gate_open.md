# Open-time signals

Paper only. Nothing was enabled. The 2022 window was not loaded.

Tried 0. Passed 0. Deflated Sharpe trials 717. New trials 0.

Entry has to be after the opening window. The free tape has the 09:15 print and the close, and no print between them. Buying the opening print after reading it is not that entry. None of these signals was scored. The trial count is unchanged.

NSE publishes the daily cash bhavcopy free. It does not publish a free historical minute file. The price already on file for a broker historical feed is Kite Connect at ₹500 a month. The free Personal plan excludes that history. Nothing was subscribed.

Not scored:

- gap_up: Not scored. The gap is known when the opening print appears. The free tape has no later price at which to enter, and buying that same open is not an entry after the window.
- opening_range_5: Not scored. No free 5-minute bars for 2016–2021, so the opening range and the volume in that window are not on this machine.
- opening_range_15: Not scored. No free 15-minute bars for 2016–2021.
- opening_volume_20d: Not scored. A 20-day average of the first 5 to 15 minutes' volume needs those minute bars.
- preopen_auction: Not scored. No free historical pre-open indicative price and quantity archive is on this machine.
- morning_announcements: Not scored. Corporate announcement files are not on this machine, and a same-morning filing has no 09:15 clock here.
- morning_results: Not scored. No results calendar with a morning timestamp is on this machine.
- morning_deals: Not scored. The bulk and block files have a date and no clock, so a same-morning deal is not known at 09:15. Prior-day deals were already tested.
- sector_at_open: Not scored. No point-in-time sector membership file is on this machine.
- nifty_at_open: Not scored. The index gap can be read from a daily open, and there is still no price after that print at which to enter.
- relative_strength_open: Not scored. Relative strength in the opening window needs minute bars for the stock and the index.

## Illustration 2026-11-17

A gap of at least 1% is visible at the opening print. No price after that print is in the free tape, so nothing was filled and nothing is enabled. The later close is what happened. It is not the entry.

- BSOFT: previous close 314.6, open 315.0, gap 0.13%, later close 304.3, open-to-close -3.40%. Gap flag False. Fill None. Auto trade False.
- MONEYVIEW: previous close 59.11, open 58.6, gap -0.86%, later close 57.93, open-to-close -1.14%. Gap flag False. Fill None. Auto trade False.
- POONAWALLA: previous close 490.5, open 492.5, gap 0.41%, later close 490.65, open-to-close -0.38%. Gap flag False. Fill None. Auto trade False.

Enabled: none.
