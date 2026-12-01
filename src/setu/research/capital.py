"""Same strategy at several starting capitals. Levels are fixed before the run."""

from __future__ import annotations

from datetime import date

import pandas as pd

from setu.quant.indicators import enrich
from setu.risk.engine import Book, Intent, RiskLimits, authorise
from setu.strategy.costs import CostSchedule, execution_drag_rate, variable_cost_rate
from setu.strategy.preservation import worst_adverse_gap

# The owner asked for these five books. ₹1,000 is the amount they can add to ₹500.
COMPARISON_CAPITALS = (500.0, 1_000.0, 10_000.0, 100_000.0, 1_000_000.0)
# Extra levels sit on a fixed grid so a threshold is a tested capital, not a fitted number.
BREAKEVEN_GRID = (
    500.0,
    1_000.0,
    2_000.0,
    5_000.0,
    10_000.0,
    25_000.0,
    50_000.0,
    100_000.0,
    250_000.0,
    500_000.0,
    1_000_000.0,
)


def result_row(result) -> dict:
    metrics = result.metrics
    start = float(metrics.get("starting_equity") or 0.0)
    end = metrics.get("ending_equity")
    return {
        "starting_equity": start,
        "ending_equity": end,
        "net_return": metrics.get("net_return"),
        "max_drawdown": metrics.get("max_drawdown"),
        "trades": metrics.get("trades"),
        "costs": metrics.get("costs"),
        "cost_drag_pct_of_start": metrics.get("cost_drag_pct_of_start"),
        "cost_drag_pct_of_average_equity": metrics.get("cost_drag_pct_of_average_equity"),
        "unaffordable_signals": metrics.get("unaffordable_signals"),
        "rejection_reasons": metrics.get("rejection_reasons") or {},
        "signals": len(result.signals),
        "median_one_share_round_trip_inr": metrics.get("median_one_share_round_trip_inr"),
        "median_one_share_round_trip_pct_of_equity": metrics.get("median_one_share_round_trip_pct_of_equity"),
        "worst_trade": metrics.get("worst_trade"),
        "net_positive": end is not None and float(end) > start,
    }


def first_net_positive(rows: list[dict]) -> float | None:
    positive = [float(row["starting_equity"]) for row in rows if row.get("net_positive")]
    return min(positive) if positive else None


def census_affordability(
    bars: dict[str, pd.DataFrame],
    meta: dict,
    limits: RiskLimits,
    costs: CostSchedule,
    capitals: tuple[float, ...] | list[float],
    start: date | None = None,
    end: date | None = None,
) -> dict[float, dict]:
    """Count symbol-sessions a flat book could buy, one name at a time.

    This is not the event backtest. Cash starts at the capital each session, with no open position.
    """
    prepared: dict[str, pd.DataFrame] = {}
    for symbol, frame in bars.items():
        if frame is None or getattr(frame, "empty", True) or symbol not in meta:
            continue
        enriched = enrich(frame.copy())
        enriched.index = [_as_date(value) for value in enriched.index]
        enriched = enriched[~pd.Index(enriched.index).duplicated(keep="last")].sort_index()
        prepared[symbol] = enriched
    totals = {
        float(capital): {
            "symbol_days": 0,
            "price_affordable_symbol_days": 0,
            "notional_affordable_symbol_days": 0,
            "risk_affordable_symbol_days": 0,
            "authorised_symbol_days": 0,
            "symbols_price_affordable": set(),
            "symbols_authorised": set(),
        }
        for capital in capitals
    }
    rate = variable_cost_rate("BUY", "NSE", costs)
    drag = execution_drag_rate(costs)
    for symbol, frame in prepared.items():
        info = meta[symbol]
        for day, row in frame.iterrows():
            if start is not None and day < start:
                continue
            if end is not None and day > end:
                continue
            close = float(row["close"])
            atr_raw = row["atr14"]
            atr = float(atr_raw) if atr_raw == atr_raw else None
            adtv_raw = row["adtv20"]
            adtv = float(adtv_raw) if adtv_raw == adtv_raw else 0.0
            if close <= 0 or atr is None or atr <= 0:
                continue
            entry = close * (1.0 + drag)
            stop = close - limits.atr_stop_mult * float(atr)
            gap = worst_adverse_gap(frame, day)
            per_share = max(entry - stop, gap)
            for capital, bucket in totals.items():
                bucket["symbol_days"] += 1
                if close <= capital:
                    bucket["price_affordable_symbol_days"] += 1
                    bucket["symbols_price_affordable"].add(symbol)
                if close <= capital * limits.max_order_notional_pct:
                    bucket["notional_affordable_symbol_days"] += 1
                if per_share > 0 and int(capital * limits.equity_risk_pct // per_share) >= 1:
                    bucket["risk_affordable_symbol_days"] += 1
                if stop <= 0 or entry <= stop:
                    continue
                decision = authorise(
                    Intent(
                        symbol=symbol,
                        company_id=info.company_id,
                        sector=info.sector,
                        side="BUY",
                        is_entry=True,
                        instrument_type="EQ",
                        entry=entry,
                        stop=stop,
                        adtv_inr=adtv,
                        adverse_gap=gap,
                    ),
                    Book(
                        equity=capital,
                        cash=capital,
                        peak_equity=capital,
                        day_start_equity=capital,
                        week_start_equity=capital,
                        month_start_equity=capital,
                    ),
                    limits,
                    buy_variable_rate=rate,
                )
                if decision.authorised:
                    bucket["authorised_symbol_days"] += 1
                    bucket["symbols_authorised"].add(symbol)
    published: dict[float, dict] = {}
    for capital, bucket in totals.items():
        published[capital] = {
            "symbol_days": bucket["symbol_days"],
            "price_affordable_symbol_days": bucket["price_affordable_symbol_days"],
            "notional_affordable_symbol_days": bucket["notional_affordable_symbol_days"],
            "risk_affordable_symbol_days": bucket["risk_affordable_symbol_days"],
            "authorised_symbol_days": bucket["authorised_symbol_days"],
            "symbols_price_affordable": len(bucket["symbols_price_affordable"]),
            "symbols_authorised": len(bucket["symbols_authorised"]),
            "authorised_symbols": sorted(bucket["symbols_authorised"]),
        }
    return published


def affordability_delta(low: dict, high: dict) -> dict[str, int]:
    keys = (
        "price_affordable_symbol_days",
        "notional_affordable_symbol_days",
        "risk_affordable_symbol_days",
        "authorised_symbol_days",
        "symbols_price_affordable",
        "symbols_authorised",
    )
    return {key: int(high.get(key, 0)) - int(low.get(key, 0)) for key in keys}


def drag_delta(low_row: dict, high_row: dict) -> dict:
    def subtract(key: str):
        left = low_row.get(key)
        right = high_row.get(key)
        if left is None or right is None:
            return None
        return float(right) - float(left)

    return {
        "cost_drag_pct_of_start": subtract("cost_drag_pct_of_start"),
        "costs": subtract("costs"),
        "trades": int(high_row.get("trades") or 0) - int(low_row.get("trades") or 0),
        "unaffordable_signals": int(high_row.get("unaffordable_signals") or 0) - int(low_row.get("unaffordable_signals") or 0),
    }


def thousand_versus_five_hundred(census_delta: dict, trade_delta: dict) -> list[str]:
    """Sentences built only from the two measured deltas."""
    lines = []
    if census_delta["authorised_symbol_days"] == 0 and census_delta["symbols_authorised"] == 0:
        lines.append(
            "On the flat-book census, ₹1,000 authorises the same number of symbol-sessions and the same number of names as ₹500."
        )
    else:
        lines.append(
            "On the flat-book census, ₹1,000 changes authorised symbol-sessions by "
            f"{census_delta['authorised_symbol_days']} and distinct authorised names by {census_delta['symbols_authorised']} versus ₹500."
        )
    lines.append(
        "Cash that can pay one share changes by "
        f"{census_delta['price_affordable_symbol_days']} symbol-sessions "
        f"({census_delta['symbols_price_affordable']} names). "
        "Sessions inside the 15% order-notional cap change by "
        f"{census_delta['notional_affordable_symbol_days']}. "
        "Sessions whose one-share risk fits the 0.25% budget change by "
        f"{census_delta['risk_affordable_symbol_days']}."
    )
    if trade_delta["trades"] == 0 and (trade_delta["cost_drag_pct_of_start"] in (None, 0.0)):
        lines.append(
            "The event backtest at ₹1,000 has the same closed-trade count as ₹500, and realised cost drag does not move."
        )
    else:
        drag = trade_delta["cost_drag_pct_of_start"]
        drag_text = "undefined" if drag is None else f"{drag:.6f}"
        lines.append(
            "The event backtest changes closed trades by "
            f"{trade_delta['trades']} and cost drag as a fraction of starting capital by {drag_text} at ₹1,000 versus ₹500."
        )
    return lines


def render_capital_report(
    rows: list[dict],
    census: dict[float, dict],
    limits: RiskLimits,
    costs: CostSchedule,
    window: str,
) -> str:
    by_capital = {float(row["starting_equity"]): row for row in rows}
    low = by_capital[500.0]
    high = by_capital[1_000.0]
    census_delta = affordability_delta(census[500.0], census[1_000.0])
    trade_delta = drag_delta(low, high)
    threshold = first_net_positive(rows)
    lines = [
        "# Capital comparison",
        "",
        "Simulated fills only. No figure below is a broker confirmation.",
        "",
        f"Window: {window}.",
        f"Risk: {limits.equity_risk_pct:.4%} of that session's equity, order notional cap {limits.max_order_notional_pct:.0%}, whole shares.",
        "Each session deploys the previous close. The census below is a separate flat book: full cash, no open position, one name at a time.",
        "",
        "## ₹1,000 versus ₹500",
        "",
    ]
    lines.extend(f"- {sentence}" for sentence in thousand_versus_five_hundred(census_delta, trade_delta))
    dp = costs.dp_charge_inr
    lines += [
        f"- The configured DP debit is ₹{dp:.2f} on each sell. Divided by starting capital, that is {dp / 500.0:.6%} of ₹500 and {dp / 1_000.0:.6%} of ₹1,000. That ratio is the tariff, not a fill.",
        "",
        "## Event backtest",
        "",
        "| Start ₹ | End ₹ | Net return | Trades | Costs ₹ | Cost drag / start | Unaffordable signals | One-share round trip ₹ | One-share round trip / equity |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for capital in BREAKEVEN_GRID:
        row = by_capital.get(float(capital))
        if row is None:
            continue
        lines.append(
            "| {start:.0f} | {end} | {net} | {trades} | {costs} | {drag} | {skip} | {one} | {one_pct} |".format(
                start=row["starting_equity"],
                end=_num(row["ending_equity"]),
                net=_num(row["net_return"]),
                trades=row["trades"],
                costs=_num(row["costs"]),
                drag=_num(row["cost_drag_pct_of_start"]),
                skip=row["unaffordable_signals"],
                one=_num(row["median_one_share_round_trip_inr"]),
                one_pct=_num(row["median_one_share_round_trip_pct_of_equity"]),
            )
        )
    if threshold is None:
        lines += [
            "",
            "None of the tested capitals finished above its starting equity. No level between these points was estimated.",
        ]
    else:
        lines += [
            "",
            f"The smallest tested capital with ending equity above the start is ₹{threshold:.0f}. Capitals between grid points were not run.",
        ]
    lines += ["", "## Flat-book census", ""]
    lines.append(
        "A symbol-session counts when that name has a close and a positive ATR. Authorised means every risk check, including liquidity, passed for at least one share."
    )
    lines.append("")
    lines.append("| Capital ₹ | Symbol-sessions | Close ≤ cash | Inside notional cap | One share fits risk | Authorised sessions | Names with close ≤ cash | Names authorised |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for capital in COMPARISON_CAPITALS:
        row = census[float(capital)]
        lines.append(
            f"| {capital:.0f} | {row['symbol_days']} | {row['price_affordable_symbol_days']} | {row['notional_affordable_symbol_days']} | "
            f"{row['risk_affordable_symbol_days']} | {row['authorised_symbol_days']} | {row['symbols_price_affordable']} | {row['symbols_authorised']} |"
        )
    lines.append("")
    for capital in (500.0, 1_000.0):
        names = census[float(capital)]["authorised_symbols"]
        shown = ", ".join(names) if names else "none"
        lines.append(f"Names the ₹{capital:.0f} census authorised at least once: {shown}.")
    lines.append("")
    return "\n".join(lines)


def _as_date(value):
    if isinstance(value, date) and not hasattr(value, "hour"):
        return value
    if hasattr(value, "date"):
        return value.date()
    return value


def _num(value) -> str:
    if value is None:
        return "undefined"
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)
