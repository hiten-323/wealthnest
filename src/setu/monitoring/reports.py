from __future__ import annotations

import json
from pathlib import Path


def write_backtest_report(result, path: Path, context: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Setu backtest report",
        "",
        "Simulated fills only. No fill in this report is broker-confirmed.",
        "",
        "## Run",
        "",
    ]
    for key, value in context.items():
        lines.append(f"- {key}: {value}")
    lines += ["", "## Notes", ""]
    for note in result.notes:
        lines.append(f"- {note}")
    lines += ["", "## Headline metrics", "", _fmt_metrics(result.metrics), "", "## Dev / validation / unseen split", ""]
    lines.append("Parameters are frozen. The split does not refit weights or limits.")
    lines.append("Trade counts are exits inside the window. Average exposure is reported on the full run only.")
    lines.append("")
    for name, metrics in result.splits.items():
        lines.append(f"### {name}")
        lines.append("")
        lines.append(_fmt_metrics(metrics))
        lines.append("")
    lines += ["## Walk-forward windows", ""]
    if not result.walk_forward:
        lines.append("Not enough sessions for a 42-session unseen window.")
    for window in result.walk_forward:
        lines.append(f"- {window.get('start')} → {window.get('end')}: net {_num(window.get('net_return'))}, trades {window.get('trades')}, max drawdown {_num(window.get('max_drawdown'))}")
    lines += ["", "## By event type and regime", ""]
    lines.append("```json")
    lines.append(json.dumps(result.grouped, indent=2, default=str))
    lines.append("```")
    lines += ["", "## Signals", ""]
    if not result.signals:
        lines.append("No events were eligible to score in this window.")
    else:
        counts: dict[str, int] = {}
        for signal in result.signals:
            counts[signal["state"]] = counts.get(signal["state"], 0) + 1
        lines.append("State counts: " + ", ".join(f"{key}={value}" for key, value in sorted(counts.items())))
        lines.append("")
        lines.append("| Date | Symbol | Event | State | Score |")
        lines.append("| --- | --- | --- | --- | --- |")
        for signal in result.signals[:40]:
            lines.append(
                f"| {signal['date']} | {signal['symbol']} | {signal['event_type']} | {signal['state']} | {signal['score']} |"
            )
        if len(result.signals) > 40:
            lines.append("")
            lines.append(f"{len(result.signals) - 40} further signals are in the JSON artifact.")
    lines += ["", "## Closed trades", ""]
    if not result.trades:
        lines.append("The book did not open a position. That is a completed result, not a missing run.")
    else:
        lines.append("| Symbol | Entry | Exit | PnL | Costs | Event |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for trade in result.trades[:40]:
            lines.append(
                f"| {trade.symbol} | {trade.entry_date} | {trade.exit_date} | {trade.pnl:.2f} | {trade.costs:.2f} | {trade.event_type} |"
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload = {
        "context": context,
        "notes": result.notes,
        "metrics": result.metrics,
        "splits": result.splits,
        "walk_forward": result.walk_forward,
        "grouped": result.grouped,
        "signals": result.signals,
        "rejections": result.rejections,
        "fills": result.fills,
        "trades": [trade.__dict__ for trade in result.trades],
    }
    path.with_suffix(".json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def write_daily_report(summary: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    label = summary.get("data_label", "UNKNOWN")
    simulated = "SIMULATED" if summary.get("simulated", True) else "UNKNOWN"
    lines = [
        "# Setu daily report",
        "",
        f"Data label: **{label}**.",
        f"Execution label: **{simulated}**. Broker-confirmed fills in this report: {summary.get('broker_confirmed_fills', 0)}.",
        "",
        "A fixture label means the prices and filings were constructed for the software path. They are not market facts.",
        "",
        "## Market",
        "",
        f"- As of: {summary.get('asof')}",
        f"- Last complete session: {summary.get('last_session')}",
        f"- Next session: {summary.get('next_session')}",
        f"- Benchmark regime: {summary.get('regime')}",
        f"- Benchmark close: {summary.get('benchmark_close')}",
        "",
        "## Provenance",
        "",
    ]
    for note in summary.get("notes", []):
        lines.append(f"- {note}")
    lines += ["", "## Verified events", ""]
    events = summary.get("events", [])
    if not events:
        lines.append("No new primary events.")
    else:
        for event in events:
            lines.append(
                f"- {event.get('published_at')} {event.get('symbol')} {event.get('event_type')} "
                f"({event.get('role')}, {event.get('source_rank')}) {event.get('source_url') or ''}"
            )
    lines += ["", "## Candidates", ""]
    signals = summary.get("signals", [])
    if not signals:
        lines.append("Nothing was scored.")
    else:
        for signal in signals:
            lines.append(
                f"- {signal.get('symbol')} {signal.get('strategy_version')} {signal.get('state')} "
                f"score {signal.get('score')}: {', '.join(signal.get('reasons') or [])}"
            )
    lines += ["", "## Orders and fills", ""]
    orders = summary.get("orders", [])
    if not orders:
        lines.append("No orders.")
    for order in orders:
        lines.append(
            f"- {order.get('client_order_id')} {order.get('side')} {order.get('symbol')} "
            f"qty {order.get('quantity')} status {order.get('status')} simulated={order.get('simulated')} "
            f"broker_confirmed={order.get('broker_confirmed')}"
        )
    lines += [
        "",
        "## Book",
        "",
        f"- Initial capital: {summary.get('starting_equity')}",
        f"- Equity: {summary.get('equity')}",
        f"- Cash: {summary.get('cash')}",
        f"- Cost drag / initial capital: {summary.get('cost_drag_pct_of_start')}",
        f"- Unaffordable signals: {summary.get('unaffordable_signals')}",
        f"- Realised PnL (ledger): {summary.get('realised_pnl')}",
        f"- Costs (ledger): {summary.get('costs')}",
        f"- Open positions: {summary.get('positions')}",
        "",
        "## Risk",
        "",
        f"- Config digest: {summary.get('config_digest')}",
        f"- Kill switch: {summary.get('kill_switch')}",
        f"- Rejections: {summary.get('rejections')}",
        "",
        "## AI",
        "",
        f"- Provider: {summary.get('ai_provider')}",
        f"- Calls: {summary.get('ai_calls')}",
        f"- Accepted: {summary.get('ai_accepted')}",
        f"- Cost USD this run: {summary.get('ai_cost_usd')}",
        f"- Month-to-date cost USD: {summary.get('ai_month_cost_usd')}",
        f"- AI versus baseline: {summary.get('ai_versus_baseline')}",
        "",
        "## Failures",
        "",
    ]
    failures = summary.get("failures", [])
    if not failures:
        lines.append("None recorded.")
    for failure in failures:
        lines.append(f"- {failure}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.with_suffix(".json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")


def _fmt_metrics(metrics: dict) -> str:
    rows = ["| Metric | Value |", "| --- | --- |"]
    for key, value in metrics.items():
        if key in {"start", "end", "sharpe_note"} or isinstance(value, dict):
            continue
        rows.append(f"| {key} | {_num(value)} |")
    if metrics.get("sharpe_note"):
        rows.append("")
        rows.append(str(metrics["sharpe_note"]))
    return "\n".join(rows)


def _num(value) -> str:
    if value is None:
        return "undefined"
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)
