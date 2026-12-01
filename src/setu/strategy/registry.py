"""Spec v2 strategies A–G. Existing candidates are reused. None are paper-enabled.

The regime classifier (F) is the outer gate. An inner candidate rule, where one
exists, is unchanged and is still off until the strategy gate enables it.
Intraday (G) has no licensed tape and no execution path.
"""

from __future__ import annotations

from dataclasses import dataclass

from setu.quant.regime import classify_regime


@dataclass(frozen=True)
class StrategySpec:
    letter: str
    family: str
    name: str
    reuses: tuple[str, ...]
    entry_regimes: frozenset[str]
    implemented: bool
    paper_enabled: bool
    note: str


REGISTRY: tuple[StrategySpec, ...] = (
    StrategySpec(
        "A",
        "trend",
        "trend",
        ("trend_regime", "rs_uptrend"),
        frozenset({"strong_up", "weak_up"}),
        True,
        False,
        "Reuses the pre-registered trend and relative-strength candidates. Both failed the gate.",
    ),
    StrategySpec(
        "B",
        "momentum",
        "momentum",
        ("rs_uptrend",),
        frozenset({"strong_up"}),
        True,
        False,
        "Relative strength versus the Nifty is the momentum rule already in the original seven.",
    ),
    StrategySpec(
        "C",
        "mean_reversion",
        "mean_reversion_range",
        (),
        frozenset({"range"}),
        True,
        False,
        "New rule, fixed parameters, not scored and not added to the trial count.",
    ),
    StrategySpec(
        "D",
        "event",
        "event_driven",
        ("positive_quarter_drift", "material_order", "buyback_uptrend", "dividend_uptrend"),
        frozenset({"strong_up", "weak_up", "range"}),
        True,
        False,
        "Reuses the four event candidates. No analyst-consensus feed is wired.",
    ),
    StrategySpec(
        "E",
        "quality_value",
        "quality_value",
        ("low_vol_quality",),
        frozenset({"strong_up", "weak_up", "range"}),
        True,
        False,
        "Reuses low-volatility quality. The separate value screen also requires cash flow, a debt limit, and a 4% earnings yield, and it fails closed without a governance list. Ratings are not on this machine. Neither rule is paper-enabled.",
    ),
    StrategySpec(
        "F",
        "regime",
        "regime_classifier",
        (),
        frozenset({"strong_up", "weak_up", "range", "weak_down", "high_vol"}),
        True,
        False,
        "Classifies the benchmark. It does not open a position. It enables or disables A–E.",
    ),
    StrategySpec(
        "G",
        "intraday",
        "intraday",
        (),
        frozenset(),
        False,
        False,
        "Blocked. No licensed intraday feed and no broker execution.",
    ),
)


def by_letter(letter: str) -> StrategySpec:
    for spec in REGISTRY:
        if spec.letter == letter:
            return spec
    raise KeyError(letter)


def regime_allows(letter: str, regime: str) -> bool:
    """F classifies every regime and never enters. G never enters. A–E need their regime."""
    spec = by_letter(letter)
    if letter in {"F", "G"} or not spec.implemented:
        return False
    return regime in spec.entry_regimes


def entries_open(regime: str) -> tuple[str, ...]:
    return tuple(spec.letter for spec in REGISTRY if regime_allows(spec.letter, regime))


def classify(close: float, dma200: float, slope60: float, ret60: float, hv20: float) -> str:
    return classify_regime(close, dma200, slope60, ret60, hv20)
