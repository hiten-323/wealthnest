"""Enable a candidate only from pre-test evidence. The untouched test is not an argument."""

from __future__ import annotations

from datetime import date

import pandas as pd

from setu.research.stats import deflated_sharpe
from setu.strategy.candidates import TEST_START

# Fixed hurdles. They were not loosened or tightened after a run.
MIN_TRADES = 30
MIN_PROFIT_FACTOR = 1.3
MAX_DRAWDOWN = 0.25
MIN_DEFLATED_SHARPE = 0.95
MIN_WALK_FORWARD_WINDOWS = 4
MIN_WALK_FORWARD_POSITIVE_FRACTION = 0.60


def assert_pre_test(equity: pd.Series) -> None:
    if equity.empty:
        return
    last = equity.index.max()
    if last >= TEST_START:
        raise RuntimeError(f"Gate received a session on or after {TEST_START.isoformat()}")


def excess_sharpe(strategy: pd.Series, cash_yield: pd.Series) -> dict[str, float | None]:
    """Daily Sharpe of strategy minus the liquid-fund return, not annualised.

    `cash_yield` is a per-session return, not a price level. The probabilistic
    Sharpe in this repo expects the per-observation ratio.
    """
    left = strategy.pct_change()
    right = cash_yield.reindex(strategy.index)
    excess = (left - right).dropna()
    if len(excess) < 3:
        return {"sharpe": None, "skew": None, "kurtosis": None, "observations": len(excess)}
    std = float(excess.std(ddof=1))
    sharpe = None if std == 0 or not pd.notna(std) else float(excess.mean() / std)
    # pandas kurtosis is excess kurtosis. The deflated-Sharpe helper wants the raw fourth moment.
    kurtosis = float(excess.kurtosis()) + 3.0 if len(excess) >= 4 else 3.0
    skew = float(excess.skew()) if len(excess) >= 3 else 0.0
    if not pd.notna(kurtosis):
        kurtosis = 3.0
    if not pd.notna(skew):
        skew = 0.0
    return {"sharpe": sharpe, "skew": skew, "kurtosis": kurtosis, "observations": int(len(excess))}


def evaluate_candidate(
    validation_equity: pd.Series,
    validation_metrics: dict,
    walk_forward: list[dict],
    cash_yield: pd.Series,
    trials: int,
) -> dict[str, object]:
    """Return pass or the list of failures. `validation_equity` must end before the test."""
    assert_pre_test(validation_equity)
    reasons: list[str] = []
    net = validation_metrics.get("net_return")
    if net is None or net <= 0:
        reasons.append("validation_net_not_positive")
    trades = int(validation_metrics.get("trades") or 0)
    if trades < MIN_TRADES:
        reasons.append("validation_trades_below_30")
    factor = validation_metrics.get("profit_factor")
    if factor is None or factor <= MIN_PROFIT_FACTOR:
        reasons.append("validation_profit_factor_not_above_1_3")
    expectancy = validation_metrics.get("avg_trade_pnl")
    if expectancy is None or expectancy <= 0:
        reasons.append("validation_expectancy_not_positive")
    drawdown = validation_metrics.get("max_drawdown")
    if drawdown is None or drawdown < -MAX_DRAWDOWN:
        reasons.append("validation_drawdown_worse_than_25pct")
    if len(walk_forward) < MIN_WALK_FORWARD_WINDOWS:
        reasons.append("walk_forward_windows_below_4")
        positive_fraction = None
    else:
        positives = sum(1 for row in walk_forward if (row.get("net_return") or 0) > 0)
        positive_fraction = positives / len(walk_forward)
        if positive_fraction < MIN_WALK_FORWARD_POSITIVE_FRACTION:
            reasons.append("walk_forward_positive_fraction_below_60pct")
        stitched = 1.0
        for row in walk_forward:
            window_net = row.get("net_return")
            if window_net is None:
                stitched = None
                break
            stitched *= 1.0 + float(window_net)
        if stitched is None or stitched <= 1.0:
            reasons.append("walk_forward_stitched_net_not_positive")
    moments = excess_sharpe(validation_equity, cash_yield)
    deflated = deflated_sharpe(
        moments["sharpe"],
        int(moments["observations"] or 0),
        trials,
        float(moments["skew"] or 0.0),
        float(moments["kurtosis"] or 3.0),
    )
    probability = deflated["deflated_sharpe_probability"]
    if probability is None or probability < MIN_DEFLATED_SHARPE:
        reasons.append("deflated_sharpe_below_95pct")
    return {
        "pass": not reasons,
        "reasons": reasons,
        "deflated_sharpe_probability": probability,
        "sharpe_haircut": deflated["sharpe_haircut"],
        "trials": trials,
        "walk_forward_windows": len(walk_forward),
        "walk_forward_positive_fraction": positive_fraction if len(walk_forward) >= MIN_WALK_FORWARD_WINDOWS else None,
        "excess_observations": moments["observations"],
    }


def crop_through(equity: pd.Series, end: date) -> pd.Series:
    if equity.empty:
        return equity
    return equity.loc[equity.index <= end]


def choose_idle_baseline(
    liquid_return: float | None,
    liquid_drawdown: float | None,
    nifty_return: float | None,
    nifty_drawdown: float | None,
) -> dict[str, object]:
    """Choose from the validation window only. A milder drawdown is a smaller loss."""
    liquid_positive = liquid_return is not None and liquid_return > 0
    nifty_positive = nifty_return is not None and nifty_return > 0
    liquid_milder_or_equal = (
        liquid_drawdown is not None and nifty_drawdown is not None and liquid_drawdown >= nifty_drawdown
    )
    if liquid_positive and liquid_milder_or_equal:
        return {
            "choice": "liquid_fund",
            "reason": "On the validation window the liquid-fund yield was positive and its drawdown was milder than or equal to the Nifty price index.",
            "selected_from": "validation_only",
        }
    options: list[tuple[str, float]] = []
    if liquid_positive:
        options.append(("liquid_fund", liquid_drawdown if liquid_drawdown is not None else -1e9))
    if nifty_positive:
        options.append(("nifty_price_index", nifty_drawdown if nifty_drawdown is not None else -1e9))
    if not options:
        return {
            "choice": "cash",
            "reason": "Neither the measured liquid-fund yield nor the Nifty price index had a positive validation return. Uninvested cash, with no imputed yield, is the fallback.",
            "selected_from": "validation_only",
        }
    options.sort(key=lambda item: (item[1], 1 if item[0] == "liquid_fund" else 0), reverse=True)
    return {
        "choice": options[0][0],
        "reason": "The validation window selected the positive-return option with the milder drawdown. A tie goes to the liquid fund.",
        "selected_from": "validation_only",
    }


def load_enabled_candidates(path=None) -> set[str]:
    """Ids allowed to trade. A missing or unreadable file enables nothing."""
    import json
    from pathlib import Path

    from setu.paths import artifact_dir
    from setu.strategy.candidates import candidate_ids

    target = Path(path) if path is not None else artifact_dir() / "strategy_gate.json"
    if not target.exists():
        return set()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    enabled = payload.get("enabled") if isinstance(payload, dict) else None
    if not isinstance(enabled, list):
        return set()
    known = set(candidate_ids())
    return {str(item) for item in enabled if str(item) in known}
