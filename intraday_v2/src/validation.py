"""Validation gate & Bailey-Lopez de Prado Deflated Sharpe Ratio (unchanged gate)."""
from __future__ import annotations
import math
import numpy as np

_EULER = 0.5772156649015329
PRIOR_TRIALS = 824


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _inverse_normal(p: float) -> float:
    if not 0 < p < 1:
        raise ValueError("probability must be in (0, 1)")
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02, 1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02, 6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00, -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0)
    if p > phigh:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1.0)


def deflated_sharpe(sharpe: float | None, observations: int, trials: int, skew: float = 0.0, kurtosis: float = 3.0) -> float | None:
    if sharpe is None or observations < 3 or trials < 1 or not math.isfinite(sharpe):
        return None
    var = (1.0 - skew * sharpe + ((kurtosis - 1.0) / 4.0) * sharpe * sharpe) / (observations - 1)
    if var <= 0 or not math.isfinite(var):
        return None
    if trials == 1:
        hurdle = 0.0
    else:
        z1 = _inverse_normal(1.0 - 1.0 / trials)
        z2 = _inverse_normal(1.0 - 1.0 / (trials * math.e))
        hurdle = math.sqrt(var) * ((1.0 - _EULER) * z1 + _EULER * z2)
    z = (sharpe - hurdle) / math.sqrt(var)
    return _normal_cdf(z)


def compute_metrics(
    trades: list[dict],
    starting_capital: float = 25000.0,
    total_trials: int = PRIOR_TRIALS + 10,
) -> dict:
    """Compute after-cost metrics and walk-forward positive window share on a list of closed trades."""
    n = len(trades)
    if n == 0:
        return {
            "trades": 0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "net_pnl": 0.0,
            "avg_trade": 0.0,
            "max_drawdown": 0.0,
            "wf_pos_share": 0.0,
            "wf_windows": 0,
            "trade_sharpe": 0.0,
            "deflated_sharpe": 0.0,
        }

    pnls = np.array([t["net_pnl"] for t in trades], dtype=float)
    wins = pnls[pnls > 0]
    losses = pnls[pnls < 0]
    gross_win = float(wins.sum()) if len(wins) else 0.0
    gross_loss = float(-losses.sum()) if len(losses) else 0.0
    pf = (gross_win / gross_loss) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)
    win_rate = float(len(wins)) / n

    # Equity curve & max drawdown
    eq = starting_capital + np.cumsum(pnls)
    curve = np.concatenate(([starting_capital], eq))
    peak = np.maximum.accumulate(curve)
    dd = np.where(peak > 0, (curve - peak) / peak, -1.0)
    max_dd = float(dd.min())

    # 6-month walk-forward windows (H1/H2 per year)
    by_half: dict[str, float] = {}
    for t in trades:
        y = t["date"][:4]
        m = int(t["date"][5:7])
        key = f"{y}-H{1 if m <= 6 else 2}"
        by_half[key] = by_half.get(key, 0.0) + t["net_pnl"]
    wf_windows = len(by_half)
    wf_pos = sum(1 for v in by_half.values() if v > 0)
    wf_pos_share = (wf_pos / wf_windows) if wf_windows > 0 else 0.0

    # Non-annualised per-trade Sharpe + higher moments for DSR
    std = float(np.std(pnls, ddof=1)) if n > 1 else 0.0
    mean = float(np.mean(pnls))
    if std > 0 and n >= 3:
        sr = mean / std
        z_arr = (pnls - mean) / std
        skew = float(np.mean(z_arr ** 3))
        kurt = float(np.mean(z_arr ** 4))
        dsr = deflated_sharpe(sr, n, total_trials, skew=skew, kurtosis=kurt)
    else:
        sr = 0.0
        dsr = 0.0

    return {
        "trades": n,
        "win_rate": round(win_rate, 4),
        "profit_factor": round(pf, 3),
        "net_pnl": round(float(pnls.sum()), 2),
        "avg_trade": round(mean, 2),
        "max_drawdown": round(max_dd, 4),
        "wf_pos_share": round(wf_pos_share, 4),
        "wf_windows": wf_windows,
        "trade_sharpe": round(sr, 4),
        "deflated_sharpe": round(dsr if dsr is not None else 0.0, 4),
    }


def evaluate_gate(holdout_metrics: dict) -> dict:
    """Apply the unchanged WealthNest validation gate on 2022+ holdout metrics."""
    reasons = []
    if holdout_metrics["trades"] < 30:
        reasons.append(f"trades<{30} ({holdout_metrics['trades']})")
    if holdout_metrics["profit_factor"] <= 1.30:
        reasons.append(f"pf<=1.30 ({holdout_metrics['profit_factor']})")
    if holdout_metrics["max_drawdown"] < -0.25:
        reasons.append(f"max_dd<-25% ({holdout_metrics['max_drawdown']*100:.1f}%)")
    if holdout_metrics["wf_pos_share"] < 0.60:
        reasons.append(f"wf_pos<60% ({holdout_metrics['wf_pos_share']*100:.1f}%)")
    if holdout_metrics["deflated_sharpe"] < 0.95:
        reasons.append(f"dsr<0.95 ({holdout_metrics['deflated_sharpe']:.4f})")
    return {
        "passed": len(reasons) == 0,
        "reasons": reasons,
    }
