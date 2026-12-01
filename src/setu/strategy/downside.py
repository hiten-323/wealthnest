"""Market-independent setups. Thresholds were fixed before any return from this search.

A signal date is a session whose close is already known. The fill, when one is
taken, is the next session's open. Nothing here reads a later close.

The in-hindsight best stock on a down day is not a setup and cannot pass.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from setu.paths import artifact_dir
from setu.strategy.candidates import TEST_START
from setu.strategy.costs import CostSchedule, execution_drag_rate, round_trip_cost
from setu.strategy.lowprice import MAX_BAR_RANGE, MIN_MEDIAN_TURNOVER, TURNOVER_LOOKBACK

# Fixed before the run. Not a grid.
DOWN_SESSIONS = 5
BETA_WINDOW = 60
BETA_MAX = 0.0
HIGH_FRACTION = 0.95
AVERAGE_WINDOW = 200
YEAR_WINDOW = 252
CATALYST_SESSIONS = 5
# A close that jumped more than this against the previous close is treated as a
# corporate-action print, not a tradable day. Fixed before the run.
MAX_ABS_CLOSE_CHANGE = 0.20
# The last scored search used 22. This search adds only the setups it actually runs.
PRIOR_DSR_TRIALS = 22

UPPER_BOUND_LABEL = "UNACHIEVABLE_IN_HINDSIGHT"


def family_trials(ran: int) -> int:
    if ran < 0:
        raise ValueError("ran")
    return PRIOR_DSR_TRIALS + ran


def next_session_after(sessions: list[date], day: date) -> date | None:
    """First session strictly after `day`. The signal session is not a fill."""
    for value in sessions:
        if value > day:
            if value >= TEST_START:
                return None
            return value
    return None


def eligible(frame: pd.DataFrame) -> pd.Series:
    """Liquidity, bar range, and the corporate-action screen. Row t uses bars through t."""
    prev = frame["prev_close"].astype(float)
    close = frame["close"].astype(float)
    high = frame["high"].astype(float)
    low = frame["low"].astype(float)
    change = close / prev - 1.0
    span = (high - low) / prev
    median = frame["turnover"].astype(float).rolling(TURNOVER_LOOKBACK).median()
    ok = prev.gt(0) & change.abs().le(MAX_ABS_CLOSE_CHANGE) & span.le(MAX_BAR_RANGE) & median.ge(MIN_MEDIAN_TURNOVER)
    return ok.fillna(False)


def _returns(frame: pd.DataFrame, nifty_return: pd.Series) -> tuple[pd.Series, pd.Series]:
    stock = frame["close"].astype(float) / frame["prev_close"].astype(float) - 1.0
    market = nifty_return.reindex(frame.index)
    return stock, market


def relative_strength_signals(frame: pd.DataFrame, nifty_return: pd.Series) -> list[tuple[date, float]]:
    """Last five Nifty-down sessions were green or ahead of the Nifty, and delivery rose.

    The score is the stock's excess return on the latest of those down sessions.
    An empty delivery column yields no signal. No later bar is read.
    """
    if "delivery_pct" not in frame.columns:
        return []
    stock, market = _returns(frame, nifty_return)
    down = market.lt(0).fillna(False).to_numpy()
    positions = np.flatnonzero(down)
    if len(positions) < DOWN_SESSIONS:
        return []
    good = ((stock > 0) | (stock > market)).fillna(False).to_numpy()
    allowed = eligible(frame).to_numpy()
    delivery = frame["delivery_pct"].to_numpy(dtype=float)
    excess = (stock - market).to_numpy(dtype=float)
    dates = list(frame.index)
    found: list[tuple[date, float]] = []
    for cursor in range(DOWN_SESSIONS - 1, len(positions)):
        window = positions[cursor - DOWN_SESSIONS + 1 : cursor + 1]
        latest = int(window[-1])
        prior = int(window[-2])
        if not bool(allowed[latest]) or not bool(good[window].all()):
            continue
        latest_delivery = delivery[latest]
        prior_delivery = delivery[prior]
        if not np.isfinite(latest_delivery) or not np.isfinite(prior_delivery):
            continue
        if not latest_delivery > prior_delivery:
            continue
        score = excess[latest]
        if not np.isfinite(score):
            continue
        found.append((dates[latest], float(score)))
    return found


def rolling_beta(stock_return: pd.Series, nifty_return: pd.Series, window: int = BETA_WINDOW) -> pd.Series:
    """Trailing beta. The current row uses returns through that row only."""
    market = nifty_return.reindex(stock_return.index)
    variance = market.rolling(window).var()
    beta = stock_return.rolling(window).cov(market) / variance
    return beta.where(variance.gt(0))


def beta_catalyst_signals(
    frame: pd.DataFrame,
    nifty_return: pd.Series,
    buy_dates: set[date] | None,
    sessions: list[date],
) -> list[tuple[date, float]]:
    """Negative or zero beta, plus a bulk or block buy in the last five sessions.

    `buy_dates` None means the deal file was not read. That is not a signal.
    """
    if not buy_dates:
        return []
    stock, _market = _returns(frame, nifty_return)
    beta = rolling_beta(stock, nifty_return)
    allowed = eligible(frame)
    order = {day: index for index, day in enumerate(sessions)}
    buys = sorted(order[day] for day in buy_dates if day in order)
    if not buys:
        return []
    dates = list(frame.index)
    found: list[tuple[date, float]] = []
    beta_values = beta.to_numpy(dtype=float)
    allowed_values = allowed.to_numpy()
    buy_cursor = 0
    for index, day in enumerate(dates):
        value = beta_values[index]
        if not bool(allowed_values[index]) or not np.isfinite(value) or value > BETA_MAX:
            continue
        place = order.get(day)
        if place is None:
            continue
        while buy_cursor < len(buys) and buys[buy_cursor] < place - (CATALYST_SESSIONS - 1):
            buy_cursor += 1
        if buy_cursor >= len(buys) or buys[buy_cursor] > place:
            continue
        found.append((day, float(-value)))
    return found


def high_while_weak_signals(
    frame: pd.DataFrame,
    nifty_close: pd.Series,
) -> list[tuple[date, float]]:
    """Close within 5% of its own 252-session high while the Nifty is under its 200-day average."""
    close = frame["close"].astype(float)
    year_high = close.rolling(YEAR_WINDOW).max()
    ratio = close / year_high
    market = nifty_close.reindex(frame.index).astype(float)
    weak = market.lt(market.rolling(AVERAGE_WINDOW).mean())
    allowed = eligible(frame) & ratio.ge(HIGH_FRACTION) & weak.fillna(False) & year_high.gt(0)
    found: list[tuple[date, float]] = []
    for day, ok, score in zip(frame.index, allowed.fillna(False).to_numpy(), ratio.to_numpy(dtype=float)):
        if bool(ok) and np.isfinite(score):
            found.append((day, float(score)))
    return found


def accept_sector_membership(rows: list[dict] | None, asof: date | None) -> dict[str, date] | None:
    """Point-in-time membership only. An undated current constituent file is refused."""
    if not rows or asof is None:
        return None
    membership: dict[str, date] = {}
    for row in rows:
        symbol = str(row.get("symbol") or "").strip().upper()
        stamp = row.get("asof")
        if not symbol or not isinstance(stamp, date):
            return None
        if stamp > asof:
            return None
        membership[symbol] = stamp
    return membership or None


def choose_entries(signals: dict[str, list[tuple[date, float]]], sessions: list[date]) -> dict[str, set[date]]:
    """One name per entry session: the highest score, then the earlier symbol on a tie.

    The book sorts symbols alphabetically, so a longer list would not keep this rank.
    The date stored is the next session, which is the only fill.
    """
    best: dict[date, tuple[float, str]] = {}
    for symbol, rows in signals.items():
        for signal_day, score in rows:
            entry = next_session_after(sessions, signal_day)
            if entry is None:
                continue
            current = best.get(entry)
            if current is None or score > current[0] or (score == current[0] and symbol < current[1]):
                best[entry] = (score, symbol)
    entries: dict[str, set[date]] = {}
    for entry, (_score, symbol) in best.items():
        entries.setdefault(symbol, set()).add(entry)
    return entries


def upper_bound_day_net(gross_return: float, capital: float, schedule: CostSchedule | None = None) -> float:
    """Rupee result of putting `capital` into a move that was already known. Not a fill."""
    schedule = schedule or CostSchedule()
    notional = float(capital)
    statutory = round_trip_cost(notional, "NSE", schedule)
    slippage = execution_drag_rate(schedule) * notional * 2.0
    return notional * float(gross_return) - statutory - slippage


def summarise_upper_bound(
    best_return_by_day: list[tuple[date, float, str, int]],
    capitals: tuple[float, ...] = (500.0, 1_000_000.0),
) -> dict:
    """`best_return_by_day` is (session, best close-to-close return, symbol, green names).

    The symbol is chosen from that session's close. It cannot be bought before the move.
    """
    schedule = CostSchedule()
    returns = [row[1] for row in best_return_by_day]
    greens = [row[3] for row in best_return_by_day]
    nets = {
        str(int(capital)): (
            None
            if not returns
            else float(np.mean([upper_bound_day_net(value, capital, schedule) for value in returns]))
        )
        for capital in capitals
    }
    return {
        "label": UPPER_BOUND_LABEL,
        "hurdles_applied": False,
        "paper_enabled": False,
        "gate_pass": False,
        "description": (
            "On each session the Nifty fell, the liquid EQ name with the highest close divided by the "
            "previous close. The name is known only after that close. This is an upper bound, not a setup."
        ),
        "down_days": len(best_return_by_day),
        "days_with_a_green_liquid_name": int(sum(1 for value in greens if value > 0)),
        "mean_green_names": None if not greens else float(np.mean(greens)),
        "mean_best_gross_return": None if not returns else float(np.mean(returns)),
        "median_best_gross_return": None if not returns else float(np.median(returns)),
        "mean_net_rupees_if_the_whole_book_had_been_that_stock": nets,
        "sample": [
            {"session": row[0].isoformat(), "symbol": row[2], "gross_return": row[1], "green_names": row[3]}
            for row in best_return_by_day[:5]
        ],
    }


def downside_path(root: Path | None = None) -> Path:
    return (root or artifact_dir()) / "strategy_gate_downside.json"


def load_shadow(root: Path | None = None) -> dict:
    """The daily screen reads this. A missing file enables nothing and invents no pass."""
    path = downside_path(root)
    if not path.exists():
        return {"status": "not_attached", "enabled": [], "setups": [], "upper_bound": None}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "unreadable", "enabled": [], "setups": [], "upper_bound": None}
    setups = []
    for row in payload.get("setups") or []:
        gate = row.get("gate") or {}
        validation = row.get("validation") or {}
        setups.append(
            {
                "id": row.get("id"),
                "status": row.get("status"),
                "ran": bool(row.get("ran")),
                "pass": bool(gate.get("pass")) if row.get("ran") else False,
                "reasons": list(gate.get("reasons") or []),
                "plain": row.get("plain"),
                "trades": validation.get("trades"),
                "profit_factor": validation.get("profit_factor"),
                "net_return": validation.get("net_return"),
                "avg_trade_pnl": validation.get("avg_trade_pnl"),
                "max_drawdown": validation.get("max_drawdown"),
            }
        )
    enabled = [item for item in (payload.get("enabled") or []) if any(row["id"] == item and row["pass"] for row in setups)]
    upper = payload.get("upper_bound") or None
    return {
        "status": "attached",
        "enabled": enabled,
        "setups": setups,
        "upper_bound": upper,
        "trials": payload.get("trials"),
        "note": payload.get("note"),
    }


PLAIN_REASONS = {
    "validation_net_not_positive": "the validation result was not positive",
    "validation_trades_below_30": "fewer than 30 trades",
    "validation_profit_factor_not_above_1_3": "profit factor was not above 1.3",
    "validation_expectancy_not_positive": "the average trade did not make money",
    "validation_drawdown_worse_than_25pct": "the drawdown was worse than 25%",
    "walk_forward_windows_below_4": "fewer than 4 walk-forward windows",
    "walk_forward_positive_fraction_below_60pct": "fewer than 60% of walk-forward windows were positive",
    "walk_forward_stitched_net_not_positive": "the walk-forward windows did not compound to a gain",
    "deflated_sharpe_below_95pct": "the deflated Sharpe probability was below 95%",
}


def render_shadow(shadow: dict) -> list[str]:
    lines = ["## Market-independent setups", ""]
    note = shadow.get("note")
    if note:
        lines.append(note)
        lines.append("")
    if not shadow.get("setups") and shadow.get("status") != "attached":
        lines.append("No downside study is attached. Nothing was invented in its place.")
        lines.append("")
        return lines
    for row in shadow.get("setups") or []:
        if row.get("ran"):
            lines.append(
                f"- {row['id']}: {'PASS' if row.get('pass') else 'FAIL'}. {row.get('plain') or ''}"
            )
        else:
            lines.append(f"- {row['id']}: not scored. {row.get('plain') or ''}")
    upper = shadow.get("upper_bound") or {}
    if upper:
        lines.append("")
        lines.append(
            f"Upper bound `{upper.get('label')}`: not a setup and not a pass. "
            f"Down days {upper.get('down_days')}. "
            f"Mean best same-day gross return {upper.get('mean_best_gross_return')}. "
            "The winning name is known only after the close."
        )
    lines.append("")
    lines.append("A failed or blocked setup is not an order. Enabled for the pilot: " + (", ".join(shadow.get("enabled") or []) or "none") + ".")
    lines.append("")
    return lines


def plain_failure(reasons: list[str], trades, profit_factor, net_return) -> str:
    if not reasons:
        return "Passed the unchanged gate."
    text = ", ".join(PLAIN_REASONS.get(reason, reason) for reason in reasons)
    trade_text = "no trades" if not trades else f"{int(trades)} trades"
    factor = "no profit factor" if profit_factor is None else f"profit factor {float(profit_factor):.3f}"
    net = "no net figure" if net_return is None else f"net {float(net_return):.3f}"
    return f"Failed: {text}. {trade_text}, {factor}, {net}."
