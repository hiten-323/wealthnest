# Setu backtest report

Simulated fills only. No fill in this report is broker-confirmed.

## Run

- universe: Nifty 50 constituents as of the 2026-10-19 NSE archive file
- window: 2025-06-01 to 2026-10-20, features warmed up from 2024-06-01
- starting_equity: 500.0
- compounding: previous session close, after realised profit and costs
- risk: preservation 0.2500% equity risk, profit-locking stops on
- events: 10938 deduped primary/update filings
- announcement_errors: 0
- price_errors: 0
- bse: blocked_or_failed
- ai: disabled for the historical run; the harness below is not an alpha claim
- generated_at: 2026-10-19T23:03:10.565914+05:30
- source_notes: ['Prices are Yahoo Finance daily bars (vendor), fetched 2026-10-19T13:16:30.743081+00:00 from https://query1.finance.yahoo.com. They are not NSE settlement files.', 'The instrument file is the Nifty 50 list retrieved 2026-10-19 from nsearchives.nseindia.com. It is current membership, so a backtest has survivorship bias.', 'Loaded cached Yahoo bars from prices_2024-06-01_2026-10-20.pkl.', 'NSE announcements requested 2025-01-01 to 2026-10-20 for 50 symbols. Rows held: 13700.', 'Announcement text is the exchange description and attachment blurb, not a parsed PDF.', 'BSE announcement fetch failed (http_403). No BSE filings were invented.', 'Fetched at 2026-10-19T17:32:39.134071+00:00.']

## Notes

- Fills are simulated. Nothing in this report is a broker confirmation.
- Orders are filled at the next session open after the information is known. After-close filings cannot fill in the session that already ended.
- Split and bonus adjustments are point-in-time. Ordinary dividends are not adjusted.
- No point-in-time membership filter was supplied on this run.
- Point-in-time financial statements were not supplied. The financial component stays at a neutral 50.
- Starting equity is 500.00 rupees. The next session deploys the previous close: cash plus open marks, after realised profit and costs.
- Quantity is a whole number of shares. A name that cannot support one share under the cash, notional, or per-share risk cap is skipped.
- A sized trade is skipped when its round-trip cost, including the flat DP debit, is at least the 2R gross target.
- A stop that gaps through fills at the open, not at the stop. Sizing uses the worse of the stop distance and the prior 60-session down gap.
- Profit-locking stops are on.
- Run mode is event.
- A daily stop assumes a fill at the stop when the low trades through it and the open does not. The intrabar path is unknown.
- Sharpe and Sortino use a zero cash rate and are undefined when returns have zero variance.

## Headline metrics

| Metric | Value |
| --- | --- |
| net_return | 0.000000 |
| cagr | 0.000000 |
| max_drawdown | 0.000000 |
| sharpe_rf0 | undefined |
| sortino_rf0 | undefined |
| win_rate | undefined |
| avg_win | undefined |
| avg_loss | undefined |
| profit_factor | undefined |
| trades | 0 |
| turnover | 0.000000 |
| avg_exposure | 0.000000 |
| avg_holding_sessions | undefined |
| costs | 0.000000 |
| slippage | 0.000000 |
| benchmark_return | -0.073944 |
| benchmark_relative_return | 0.073944 |
| ending_equity | 500.000000 |
| worst_trade | undefined |
| worst_day | 0.000000 |
| worst_month | 0.000000 |
| longest_losing_streak | 0 |
| loss_probability | undefined |
| starting_equity | 500.000000 |
| cost_drag_pct_of_start | 0.000000 |
| cost_drag_pct_of_average_equity | 0.000000 |
| unaffordable_signals | 93 |
| median_one_share_round_trip_inr | 19.091235 |
| median_one_share_round_trip_pct_of_equity | 0.038182 |

Sharpe and Sortino use a zero risk-free rate. They are undefined when variance is zero.

## Dev / validation / unseen split

Parameters are frozen. The split does not refit weights or limits.
Trade counts are exits inside the window. Average exposure is reported on the full run only.

### dev

| Metric | Value |
| --- | --- |
| net_return | 0.000000 |
| cagr | 0.000000 |
| max_drawdown | 0.000000 |
| sharpe_rf0 | undefined |
| sortino_rf0 | undefined |
| win_rate | undefined |
| avg_win | undefined |
| avg_loss | undefined |
| profit_factor | undefined |
| trades | 0 |
| turnover | 0.000000 |
| avg_exposure | undefined |
| avg_holding_sessions | undefined |
| costs | 0 |
| slippage | 0 |
| benchmark_return | -0.076750 |
| benchmark_relative_return | 0.076750 |
| ending_equity | 500.000000 |
| worst_trade | undefined |
| worst_day | 0.000000 |
| worst_month | 0.000000 |
| longest_losing_streak | 0 |
| loss_probability | undefined |

Sharpe and Sortino use a zero risk-free rate. They are undefined when variance is zero.

### validation

| Metric | Value |
| --- | --- |
| net_return | 0.000000 |
| cagr | 0.000000 |
| max_drawdown | 0.000000 |
| sharpe_rf0 | undefined |
| sortino_rf0 | undefined |
| win_rate | undefined |
| avg_win | undefined |
| avg_loss | undefined |
| profit_factor | undefined |
| trades | 0 |
| turnover | 0.000000 |
| avg_exposure | undefined |
| avg_holding_sessions | undefined |
| costs | 0 |
| slippage | 0 |
| benchmark_return | 0.083985 |
| benchmark_relative_return | -0.083985 |
| ending_equity | 500.000000 |
| worst_trade | undefined |
| worst_day | 0.000000 |
| worst_month | 0.000000 |
| longest_losing_streak | 0 |
| loss_probability | undefined |

Sharpe and Sortino use a zero risk-free rate. They are undefined when variance is zero.

### unseen_test

| Metric | Value |
| --- | --- |
| net_return | 0.000000 |
| cagr | 0.000000 |
| max_drawdown | 0.000000 |
| sharpe_rf0 | undefined |
| sortino_rf0 | undefined |
| win_rate | undefined |
| avg_win | undefined |
| avg_loss | undefined |
| profit_factor | undefined |
| trades | 0 |
| turnover | 0.000000 |
| avg_exposure | undefined |
| avg_holding_sessions | undefined |
| costs | 0 |
| slippage | 0 |
| benchmark_return | -0.054605 |
| benchmark_relative_return | 0.054605 |
| ending_equity | 500.000000 |
| worst_trade | undefined |
| worst_day | 0.000000 |
| worst_month | 0.000000 |
| longest_losing_streak | 0 |
| loss_probability | undefined |

Sharpe and Sortino use a zero risk-free rate. They are undefined when variance is zero.

## Walk-forward windows

- 2026-02-06 → 2026-04-10: net 0.000000, trades 0, max drawdown 0.000000
- 2026-04-13 → 2026-06-12: net 0.000000, trades 0, max drawdown 0.000000
- 2026-06-15 → 2026-08-12: net 0.000000, trades 0, max drawdown 0.000000
- 2026-08-13 → 2026-10-13: net 0.000000, trades 0, max drawdown 0.000000

## By event type and regime

```json
{
  "by_event": {},
  "by_regime": {}
}
```

## Signals

State counts: AVOID=38, BUY_CANDIDATE=93, NO_TRADE=6189, WATCHLIST=1552

| Date | Symbol | Event | State | Score |
| --- | --- | --- | --- | --- |
| 2025-06-02 | BAJAJ-AUTO | press_release | NO_TRADE | 59.8 |
| 2025-06-02 | M&M | general_update | NO_TRADE | 57.8 |
| 2025-06-02 | NTPC | general_update | NO_TRADE | 47.8 |
| 2025-06-02 | COALINDIA | general_update | NO_TRADE | 52.55 |
| 2025-06-02 | TRENT | general_update | NO_TRADE | 62.8 |
| 2025-06-02 | BEL | general_update | NO_TRADE | 60.05 |
| 2025-06-02 | EICHERMOT | general_update | NO_TRADE | 57.8 |
| 2025-06-02 | ONGC | general_update | NO_TRADE | 47.55 |
| 2025-06-02 | ONGC | general_update | NO_TRADE | 47.55 |
| 2025-06-02 | MARUTI | press_release | NO_TRADE | 59.8 |
| 2025-06-02 | MAXHEALTH | general_update | NO_TRADE | 62.8 |
| 2025-06-02 | SHRIRAMFIN | split | NO_TRADE | 60.8 |
| 2025-06-02 | TCS | general_update | NO_TRADE | 47.8 |
| 2025-06-02 | TCS | newspaper | NO_TRADE | 45.8 |
| 2025-06-02 | TMPV | press_release | NO_TRADE | 58.05 |
| 2025-06-02 | TATASTEEL | general_update | NO_TRADE | 62.55 |
| 2025-06-02 | TATACONSUM | general_update | NO_TRADE | 59.3 |
| 2025-06-02 | ETERNAL | general_update | NO_TRADE | 54.8 |
| 2025-06-02 | M&M | regulatory | NO_TRADE | 58.8 |
| 2025-06-02 | POWERGRID | general_update | NO_TRADE | 57.8 |
| 2025-06-02 | NTPC | general_update | NO_TRADE | 47.8 |
| 2025-06-02 | TMPV | general_update | NO_TRADE | 57.55 |
| 2025-06-02 | ASIANPAINT | general_update | NO_TRADE | 49.3 |
| 2025-06-02 | MARUTI | general_update | NO_TRADE | 59.3 |
| 2025-06-02 | HDFCLIFE | general_update | WATCHLIST | 69.3 |
| 2025-06-02 | EICHERMOT | general_update | NO_TRADE | 57.8 |
| 2025-06-02 | COALINDIA | board_change | NO_TRADE | 56.55 |
| 2025-06-02 | TITAN | general_update | WATCHLIST | 69.3 |
| 2025-06-02 | ITC | regulatory | NO_TRADE | 50.05 |
| 2025-06-02 | ONGC | general_update | NO_TRADE | 47.55 |
| 2025-06-02 | COALINDIA | general_update | NO_TRADE | 52.55 |
| 2025-06-02 | EICHERMOT | general_update | NO_TRADE | 57.8 |
| 2025-06-02 | INFY | regulatory | NO_TRADE | 53.8 |
| 2025-06-02 | HINDALCO | general_update | NO_TRADE | 47.8 |
| 2025-06-02 | HCLTECH | general_update | NO_TRADE | 57.8 |
| 2025-06-02 | BHARTIARTL | acquisition | WATCHLIST | 79.3 |
| 2025-06-02 | ADANIPORTS | general_update | NO_TRADE | 62.55 |
| 2025-06-02 | ICICIBANK | general_update | WATCHLIST | 69.3 |
| 2025-06-02 | JSWSTEEL | order_win | NO_TRADE | 58.05 |
| 2025-06-02 | GRASIM | general_update | NO_TRADE | 54.3 |

7832 further signals are in the JSON artifact.

## Closed trades

The book did not open a position. That is a completed result, not a missing run.
