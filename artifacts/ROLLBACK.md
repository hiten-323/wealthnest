# Rollback

This desk has no live orders to unwind. Rollback means returning the paper process to the last known code and leaving the stock gate closed.

## Before a change

1. Confirm `SETU_LIVE_TRADING_ENABLED` is false and `SETU_TRADING_MODE` is `paper`.
2. Note the git revision (`git rev-parse HEAD`) and the artifact timestamps under `artifacts/`.
3. Copy the SQLite file `data/setu.db` if it exists. `setu` backup writes a copy under `data/backups/` for that file. Do not commit the database.

## Return to the previous revision

1. Stop `setu serve`. The scheduler stops with the process. No exchange session is left open because no broker socket is opened.
2. Check out the previous revision. Do not delete `data/cache/` unless the bad revision corrupted it. Caches are inputs, not orders.
3. Reinstall with `pip install -e ".[dev]"`.
4. Run `python3 -m pytest -q`.
5. Start `setu serve` only in paper mode. `/health` must report `live_trading_enabled: false` and `execution: paper_simulated`.

## After a bad paper session

1. Engage the emergency stop from `/operations` by confirming `stop`, or leave the process stopped.
2. Read `orders`, `trade_ledger`, and `decision_records`. Paper rows are `simulated` and `broker_confirmed` is false.
3. Do not delete ledger rows to hide a mistake. Mark the session in the audit log and restore the database file from the backup if the tables themselves are corrupt.
4. Pending paper entries are cancelled by the kill switch. Open paper positions are not liquidated by that switch. Close them only with a new simulated decision, or restore the backup.
5. The stock gate files `strategy_gate*.json` stay enabled-empty unless a candidate has actually passed. Do not hand-edit `enabled` to true.

## What this procedure does not do

It does not cancel a broker order. There is no broker session. It does not restore a static IP, an algo id, or a paid data subscription, because none was purchased.
