# WealthNest intraday v2 (fresh Indian intraday paper desk, 23 Dec 2026)

Paper trading only, NSE cash equities, Rs 25,000 paper capital, no leverage. No rule passed the unchanged validation gate, so the daily decision is NO TRADE.

- `DESIGN.md`: six-role desk design and pre-declared rules R01-R14.
- `RESULTS.md`: holdout results after realistic costs (862 cumulative trials, 0 passed).
- `src/`: backtests, factor collection, costs, validation, daily paper runner.
- `data/`: free point-in-time factor data (daily macro, NSE announcements, board meetings, corporate actions, macro calendar).
- `artifacts/`: backtest outputs and paper decisions.
- `tools/backfill_smartapi_1m.py`: read-only SmartAPI 1-minute downloader. It reads credentials only from environment variables and a local secret file; none are stored here.

Not included: the 1-minute price archive (about 670 MB, under `/workspace/wealthnest-data/smartapi_1m/` on the box) and the raw unadjusted backups of repaired split files. Scripts use absolute `/workspace/...` paths from the box.
