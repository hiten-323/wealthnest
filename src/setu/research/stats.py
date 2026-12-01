"""Deflated Sharpe and a bootstrap of the trades that actually happened.

The formulas follow Bailey and López de Prado's probabilistic Sharpe. Trial count
is an input so the caller has to say how many configurations were examined.
"""

from __future__ import annotations

import math

import numpy as np

_EULER = 0.5772156649015329


def deflated_sharpe(sharpe: float | None, observations: int, trials: int, skew: float = 0.0, kurtosis: float = 3.0) -> dict[str, float | None]:
    """Probability that the observed Sharpe beats the best Sharpe expected from `trials` noise strategies.

    `kurtosis` is the raw fourth moment (3 for a normal distribution), not excess kurtosis.
    """
    if sharpe is None or observations < 3 or trials < 1 or not math.isfinite(sharpe):
        return {"deflated_sharpe_probability": None, "sharpe_haircut": None, "trials": trials}
    variance = (1 - skew * sharpe + ((kurtosis - 1) / 4) * sharpe * sharpe) / (observations - 1)
    if variance <= 0 or not math.isfinite(variance):
        return {"deflated_sharpe_probability": None, "sharpe_haircut": None, "trials": trials}
    if trials == 1:
        hurdle = 0.0
    else:
        z1 = _inverse_normal(1 - 1 / trials)
        z2 = _inverse_normal(1 - 1 / (trials * math.e))
        hurdle = math.sqrt(variance) * ((1 - _EULER) * z1 + _EULER * z2)
    z = (sharpe - hurdle) / math.sqrt(variance)
    return {
        "deflated_sharpe_probability": _normal_cdf(z),
        "sharpe_haircut": hurdle,
        "trials": trials,
    }


def bootstrap_trades(pnls: list[float], starting_equity: float, draws: int = 2000, seed: int = 7) -> dict[str, float | None]:
    """Resample the closed-trade PnLs. This does not invent a new return distribution."""
    if not pnls or starting_equity <= 0:
        return {"draws": 0, "terminal_p05": None, "max_drawdown_p95": None, "loss_probability": None}
    losses = sum(1 for value in pnls if value <= 0)
    rng = np.random.default_rng(seed)
    array = np.asarray(pnls, dtype=float)
    terminals = np.empty(draws)
    drawdowns = np.empty(draws)
    for i in range(draws):
        sample = rng.choice(array, size=len(array), replace=True)
        equity = starting_equity + np.cumsum(sample)
        peak = np.maximum.accumulate(np.concatenate(([starting_equity], equity)))
        path = np.concatenate(([starting_equity], equity))
        dd = path / peak - 1.0
        terminals[i] = path[-1]
        drawdowns[i] = float(dd.min())
    return {
        "draws": draws,
        "seed": seed,
        "terminal_p05": float(np.quantile(terminals, 0.05)),
        "terminal_p50": float(np.quantile(terminals, 0.50)),
        "max_drawdown_p95": float(np.quantile(drawdowns, 0.05)),
        "loss_probability": losses / len(pnls),
    }


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _inverse_normal(probability: float) -> float:
    """Acklam's rational approximation. Used so this module does not need SciPy."""
    if not 0 < probability < 1:
        raise ValueError("probability must sit in (0, 1)")
    a = [ -3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02, 1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02, 6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00, -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
    plow = 0.02425
    phigh = 1 - plow
    if probability < plow:
        q = math.sqrt(-2 * math.log(probability))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if probability > phigh:
        q = math.sqrt(-2 * math.log(1 - probability))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = probability - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
