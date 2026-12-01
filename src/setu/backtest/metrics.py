from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd


@dataclass
class ClosedTrade:
    symbol: str
    qty: int
    entry_date: date
    exit_date: date
    entry_price: float
    exit_price: float
    pnl: float
    costs: float
    slippage: float
    event_type: str
    regime: str
    holding_sessions: int


def max_drawdown(equity: pd.Series) -> float | None:
    if equity.empty:
        return None
    peak = equity.cummax()
    dd = equity / peak - 1.0
    return float(dd.min())


def _cagr(equity: pd.Series) -> float | None:
    if len(equity) < 2 or equity.iloc[0] <= 0:
        return None
    growth = float(equity.iloc[-1] / equity.iloc[0])
    if growth <= 0:
        return None
    years = (len(equity) - 1) / 252.0
    if years <= 0:
        return None
    return float(growth ** (1 / years) - 1)


def _sharpe(returns: pd.Series) -> float | None:
    if len(returns) < 2:
        return None
    std = float(returns.std(ddof=1))
    if std == 0 or not np.isfinite(std):
        return None
    return float(np.sqrt(252) * returns.mean() / std)


def _sortino(returns: pd.Series) -> float | None:
    downside = returns[returns < 0]
    if len(returns) < 2 or downside.empty:
        return None
    std = float(downside.std(ddof=1))
    if std == 0 or not np.isfinite(std):
        return None
    return float(np.sqrt(252) * returns.mean() / std)


def summarise(
    equity: pd.Series,
    benchmark: pd.Series,
    trades: list[ClosedTrade],
    fills_notional: float,
    costs: float,
    slippage: float,
    exposure: float,
) -> dict[str, object]:
    returns = equity.pct_change().dropna()
    bench = benchmark.reindex(equity.index).dropna()
    bench_returns = bench.pct_change().dropna()
    wins = [t for t in trades if t.pnl > 0]
    losses = [t for t in trades if t.pnl <= 0]
    gross_win = sum(t.pnl for t in wins)
    gross_loss = abs(sum(t.pnl for t in losses))
    start = float(equity.iloc[0]) if len(equity) else None
    end = float(equity.iloc[-1]) if len(equity) else None
    net = None if start in (None, 0) or end is None else end / start - 1
    bench_net = None
    if len(bench) >= 2 and bench.iloc[0] > 0:
        bench_net = float(bench.iloc[-1] / bench.iloc[0] - 1)
    avg_equity = float(equity.mean()) if len(equity) else None
    turnover = None if not avg_equity else fills_notional / avg_equity
    if exposure is None:
        exposure_value = None
    else:
        exposure_value = exposure
    return {
        "net_return": net,
        "cagr": _cagr(equity),
        "max_drawdown": max_drawdown(equity),
        "sharpe_rf0": _sharpe(returns),
        "sortino_rf0": _sortino(returns),
        "win_rate": None if not trades else len(wins) / len(trades),
        "avg_win": None if not wins else gross_win / len(wins),
        "avg_loss": None if not losses else -gross_loss / len(losses),
        "profit_factor": None if not trades or gross_loss == 0 else gross_win / gross_loss,
        "trades": len(trades),
        "turnover": turnover,
        "avg_exposure": exposure_value,
        "avg_holding_sessions": None if not trades else float(np.mean([t.holding_sessions for t in trades])),
        "costs": costs,
        "slippage": slippage,
        "benchmark_return": bench_net,
        "benchmark_relative_return": None if net is None or bench_net is None else net - bench_net,
        "ending_equity": end,
        "worst_trade": None if not trades else min(trade.pnl for trade in trades),
        "worst_day": None if returns.empty else float(returns.min()),
        "worst_month": _worst_month(equity),
        "longest_losing_streak": _losing_streak(trades),
        "loss_probability": None if not trades else len(losses) / len(trades),
        "sharpe_note": "Sharpe and Sortino use a zero risk-free rate. They are undefined when variance is zero.",
    }


def slice_metrics(equity: pd.Series, benchmark: pd.Series, trades: list[ClosedTrade]) -> dict[str, dict]:
    """Fixed-parameter dev / validation / unseen split by time. Nothing is refit."""
    if equity.empty:
        return {}
    n = len(equity)
    cuts = [0, int(n * 0.6), int(n * 0.8), n]
    names = ["dev", "validation", "unseen_test"]
    out = {}
    for name, left, right in zip(names, cuts[:-1], cuts[1:]):
        window = equity.iloc[left:right]
        if window.empty:
            continue
        start, end = window.index[0], window.index[-1]
        subset = [t for t in trades if start <= t.exit_date <= end]
        bench = benchmark.reindex(window.index)
        out[name] = summarise(
            window,
            bench,
            subset,
            _closed_notional(subset),
            sum(t.costs for t in subset),
            sum(t.slippage for t in subset),
            None,
        )
        out[name]["start"] = str(start)
        out[name]["end"] = str(end)
    return out


def walk_forward(equity: pd.Series, benchmark: pd.Series, trades: list[ClosedTrade], test_sessions: int = 42) -> list[dict]:
    """Rolling unseen windows with frozen parameters. There is no in-sample search."""
    rows = []
    if len(equity) < test_sessions * 2:
        return rows
    start = int(len(equity) * 0.5)
    while start + test_sessions <= len(equity):
        window = equity.iloc[start : start + test_sessions]
        begin, end = window.index[0], window.index[-1]
        subset = [t for t in trades if begin <= t.exit_date <= end]
        metrics = summarise(
            window,
            benchmark.reindex(window.index),
            subset,
            _closed_notional(subset),
            sum(t.costs for t in subset),
            sum(t.slippage for t in subset),
            None,
        )
        metrics["start"] = str(begin)
        metrics["end"] = str(end)
        rows.append(metrics)
        start += test_sessions
    return rows


def group_trades(trades: list[ClosedTrade]) -> dict[str, dict[str, dict]]:
    by_event: dict[str, list[ClosedTrade]] = defaultdict(list)
    by_regime: dict[str, list[ClosedTrade]] = defaultdict(list)
    for trade in trades:
        by_event[trade.event_type].append(trade)
        by_regime[trade.regime].append(trade)
    return {
        "by_event": {key: _mini(val) for key, val in by_event.items()},
        "by_regime": {key: _mini(val) for key, val in by_regime.items()},
    }


def period_metrics(equity: pd.Series, benchmark: pd.Series, trades: list[ClosedTrade], start: date, end: date) -> dict:
    """Equity-curve slice. Trade counts are exits inside the window. Exposure is not recomputed."""
    if equity.empty:
        return {}
    window = equity.loc[(equity.index >= start) & (equity.index <= end)]
    if window.empty:
        return {"start": str(start), "end": str(end), "sessions": 0, "trades": 0}
    subset = [trade for trade in trades if start <= trade.exit_date <= end]
    metrics = summarise(
        window,
        benchmark.reindex(window.index),
        subset,
        _closed_notional(subset),
        sum(trade.costs for trade in subset),
        sum(trade.slippage for trade in subset),
        None,
    )
    metrics["start"] = str(start)
    metrics["end"] = str(end)
    metrics["sessions"] = int(len(window))
    return metrics


def _worst_month(equity: pd.Series) -> float | None:
    if len(equity) < 2:
        return None
    series = equity.copy()
    series.index = pd.to_datetime(series.index)
    monthly = series.resample("ME").last().pct_change().dropna()
    if monthly.empty:
        return None
    return float(monthly.min())


def _losing_streak(trades: list[ClosedTrade]) -> int:
    streak = longest = 0
    for trade in sorted(trades, key=lambda item: (item.exit_date, item.symbol)):
        if trade.pnl <= 0:
            streak += 1
            longest = max(longest, streak)
        else:
            streak = 0
    return longest


def _closed_notional(trades: list[ClosedTrade]) -> float:
    return sum(trade.qty * (trade.entry_price + trade.exit_price) for trade in trades)


def _mini(trades: list[ClosedTrade]) -> dict[str, float | int | None]:
    pnl = sum(t.pnl for t in trades)
    wins = sum(1 for t in trades if t.pnl > 0)
    return {"trades": len(trades), "pnl": pnl, "win_rate": None if not trades else wins / len(trades)}
