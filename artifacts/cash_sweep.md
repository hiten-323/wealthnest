# Overnight cash sweep

Paper only. No live order was sent. No NAV in this note was typed in by hand.

Variant: `trading_buffer`. The sweep works for 09:15 availability: False.

Booked net gain, after loads, the figure that enters the paper result:

- ₹500: ₹0.00 per day
- ₹25,000: ₹0.00 per day

trading buffer keeps the funded cash for the 09:15 open.

Why this variant: a subscription after the 15:30 close is after SEBI's 13:30 purchase cut-off for liquid and overnight funds (SEBI/HO/IMD/DF2/CIR/P/2019/101 dated 20 September 2019, modifying Cir/IMD/DF/19/2010). The applicable purchase NAV is the closing NAV of the day immediately preceding the next business day. Redemption proceeds are credited on T+1 to the bank, so they are not in the broker at the next 09:15. Instant redemption is capped at the lower of ₹50,000 and 90% of the folio, and HDFC Overnight Direct's scheme summary does not offer it. SBI offers it on SBI Liquid and SBI Overnight only, with a ₹1,000 minimum, and the credit is IMPS to the bank. At ₹500 the SBI minimum is not met, because 90% of the folio is ₹450. At ₹25,000 the same facility would allow ₹22,500, and that credit would still land in the bank rather than the broker at 09:15. This book does not open an SBI folio. The buffer is the whole trading float. Surplus above the float would be the only sweep, and both the ₹500 book and the ₹25,000 illustration have surplus ₹0.

Scheme: HDFC Overnight Fund - Growth Option - Direct Plan, AMFI 119110, ISIN INF179KB1HT1. Exit load NIL (`https://portal.amfiindia.com/spages/SSD_869.pdf`, field 22). Minimum application ₹100. Source: https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx. Retrieved 2026-10-27T12:10:45+05:30.

Observed accrual label: NOT_APPLIED. applied_to_paper_pnl: False. This is not the paper book's profit.

Backtest window 2016-01-01 to 2021-12-31. Published days 1817. Gaps longer than one calendar day: 317. Longest published gap: 4 calendar days. A missing date is not filled. Weekend and holiday accrual is the change between the published NAVs on either side of the gap, or the Saturday and Sunday NAV when AMFI published one.

Rupees per calendar day after stamp duty (0.005% on purchases from 1 July 2020, and none before that) and exit load. Overnight exit load is nil. Not booked:

- ₹500: ₹0.063212 per day (1816 intervals, 2191 calendar days, total ₹138.496944, stamp ₹11.375, exit load ₹0.0, excluded discontinuities 0)
- ₹25000: ₹3.160587 per day (1816 intervals, 2191 calendar days, total ₹6924.847195, stamp ₹568.75, exit load ₹0.0, excluded discontinuities 0)

Quantum Liquid Fund - Direct Plan Growth Option (103734) over the same window, on the days AMFI published that scheme, with the graded liquid exit load (0.0070% on a 1-calendar-day hold for allotments from 20 October 2019). Not chosen and not booked:

- ₹500: ₹0.052894 per day
- ₹25000: ₹2.644707 per day

The same cut-off and T+1 payout apply. The graded exit load is charged on a liquid fund. HDFC Overnight Direct states exit load NIL, so the overnight scheme is the cleaner park for a one-day hold.

Daily paper run, latest published gap on or before the session. Not booked:

- ₹500: ₹0.052873 per day from 2026-10-25 at 4109.697 to 2026-10-26 at 4110.3371 (holding 1 calendar day(s), gain ₹0.052873)
- ₹25000: ₹2.643645 per day from 2026-10-25 at 4109.697 to 2026-10-26 at 4110.3371 (holding 1 calendar day(s), gain ₹2.643645)

The stock gate was not rescored. hurdles_applied is false. No strategy was enabled.
