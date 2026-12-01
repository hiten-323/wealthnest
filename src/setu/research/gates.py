"""Gates that block a later live path. None of them place an order."""

from __future__ import annotations

import math


def paper_promotion_gate(sessions: int, trades: int, mean_trade_pnl: float | None, trade_pnl_std: float | None) -> dict[str, object]:
    """Three months of paper sessions, then a t-test against a zero mean trade.

    A short sample does not pass. Failing this gate is the expected state of a new book.
    """
    reasons: list[str] = []
    if sessions < 63:
        reasons.append("paper_history_under_three_months")
    if trades < 30:
        reasons.append("fewer_than_30_closed_paper_trades")
    if mean_trade_pnl is None or trade_pnl_std is None or trade_pnl_std <= 0 or trades < 2:
        reasons.append("trade_pnl_variance_unavailable")
        t_stat = None
    else:
        t_stat = mean_trade_pnl / (trade_pnl_std / math.sqrt(trades))
        if t_stat <= 1.96:
            reasons.append("mean_trade_not_distinguishable_from_zero_at_95pct")
    return {"pass": not reasons, "reasons": reasons, "t_stat": t_stat, "required_sessions": 63, "required_trades": 30}


def drift_status(paper_sharpe: float | None, backtest_sharpe: float | None, paper_sessions: int, band: float = 1.0) -> dict[str, object]:
    """Deactivate new entries when a long paper sample falls more than `band` Sharpe points below the backtest.

    The band is fixed. A short paper sample is not used as evidence of failure.
    """
    if paper_sessions < 63 or paper_sharpe is None or backtest_sharpe is None:
        return {"action": "keep_monitoring", "reason": "insufficient_sample", "deactivate_entries": False}
    if paper_sharpe < backtest_sharpe - band:
        return {"action": "deactivate_entries", "reason": "paper_sharpe_below_backtest_band", "deactivate_entries": True}
    return {"action": "keep_entries_open", "reason": "within_band", "deactivate_entries": False}


def bhavcopy_gate(compared: int, mismatches: int, tolerance: float = 0.005) -> dict[str, object]:
    """Fail closed when a same-day NSE bhavcopy disagrees with the vendor bars.

    `mismatches` counts names whose close differs by more than `tolerance`. Zero rows is a failure,
    not a pass: the check did not run.
    """
    if compared <= 0:
        return {"pass": False, "reason": "bhavcopy_not_compared", "compared": 0, "mismatches": mismatches}
    if mismatches:
        return {"pass": False, "reason": "vendor_close_disagrees_with_bhavcopy", "compared": compared, "mismatches": mismatches, "tolerance": tolerance}
    return {"pass": True, "reason": "closes_within_tolerance", "compared": compared, "mismatches": 0, "tolerance": tolerance}
