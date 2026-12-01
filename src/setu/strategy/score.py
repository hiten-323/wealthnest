from __future__ import annotations

from dataclasses import asdict, dataclass, field

from setu.quant.regime import entries_allowed
from setu.strategy.quality import FinancialView, financial_component

STRATEGY_VERSION = "baseline-event-v1"
AI_STRATEGY_VERSION = "ai-assisted-v1"

WEIGHTS = {
    "event": 25.0,
    "trend": 25.0,
    "volume": 15.0,
    "credibility": 15.0,
    "financial": 10.0,
    "timing": 10.0,
}

EVENT_QUALITY = {
    "order_win": 82,
    "buyback": 78,
    "results": 70,
    "acquisition": 66,
    "bonus": 60,
    "split": 52,
    "dividend": 48,
    "board_outcome": 46,
    "credit_rating": 42,
    "ceo_change": 40,
    "cfo_change": 40,
    "board_change": 36,
    "auditor_change": 34,
    "pledge": 28,
    "regulatory": 24,
    "restructuring": 30,
    "disposal": 28,
    "press_release": 22,
    "presentation": 24,
    "analyst_meet": 18,
    "shareholder_meeting": 16,
    "clarification": 14,
    "newspaper": 12,
    "auditor_resignation": 12,
    "insolvency": 8,
    "trading_window": 6,
    "general_update": 20,
}

AVOID_TYPES = {"insolvency", "auditor_resignation"}
SOURCE_CREDIBILITY = {
    "exchange_filing": 92,
    "company_ir": 76,
    "licensed_data": 62,
    "reputable_media": 48,
    "social": 0,
}


@dataclass
class FeatureSet:
    close: float
    dma20: float | None
    dma50: float | None
    dma200: float | None
    atr14: float | None
    slope60: float | None
    ret20: float | None
    ret60: float | None
    ret120: float | None
    rs_nifty60: float | None
    rs_sector60: float | None
    rel_volume20: float | None
    abnormal_traded_value: float | None
    adtv20: float | None
    hv20: float | None
    gap_frequency60: float | None


@dataclass
class ScoreInput:
    event_type: str
    source_rank: str
    sufficient_source: bool
    social_only: bool
    materiality_ratio: float | None
    features: FeatureSet
    regime: str
    stale: bool
    restricted: bool
    financials_available: bool = False
    financial_view: FinancialView | None = None
    entry_cost_rate: float = 0.003
    exit_cost_rate: float = 0.003
    drag_rate: float = 0.0007


@dataclass
class ScoreResult:
    score: float
    state: str
    components: dict[str, float]
    reasons: list[str]
    expected_gross_return: float | None
    expected_net_return: float | None
    estimated_entry: float | None
    stop: float | None
    strategy_version: str = STRATEGY_VERSION
    weights: dict[str, float] = field(default_factory=lambda: dict(WEIGHTS))

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def score_event(item: ScoreInput, min_adtv: float = 50_000_000.0) -> ScoreResult:
    reasons: list[str] = []
    features = item.features
    components = {
        "event": _event_component(item, reasons),
        "trend": _trend_component(features, reasons),
        "volume": _volume_component(features, min_adtv, reasons),
        "credibility": _credibility_component(item, reasons),
        "financial": 0.0,
        "timing": 0.0,
    }
    financial, financial_reasons = financial_component(item.financial_view if item.financials_available else None)
    components["financial"] = financial
    reasons.extend(financial_reasons)
    estimated_entry, stop, gross, net = _payoff(item)
    components["timing"] = _timing_component(features, net, reasons)
    total = sum(components[name] * WEIGHTS[name] / 100.0 for name in WEIGHTS)
    state = _state(total, item, features, net, reasons)
    return ScoreResult(
        score=round(total, 2),
        state=state,
        components=components,
        reasons=reasons,
        expected_gross_return=gross,
        expected_net_return=net,
        estimated_entry=estimated_entry,
        stop=stop,
    )


def _event_component(item: ScoreInput, reasons: list[str]) -> float:
    base = float(EVENT_QUALITY.get(item.event_type, 20))
    if item.materiality_ratio is not None:
        if item.materiality_ratio >= 0.10:
            base += 15
        elif item.materiality_ratio >= 0.05:
            base += 8
        reasons.append(f"materiality_ratio={item.materiality_ratio:.4f}")
    else:
        reasons.append("materiality_ratio_unavailable")
    return float(min(100.0, base))


def _trend_component(features: FeatureSet, reasons: list[str]) -> float:
    points = 0.0
    if _above(features.close, features.dma20):
        points += 20
    if _above(features.dma20, features.dma50):
        points += 20
    if features.dma200 is None:
        reasons.append("dma200_unavailable")
    elif _above(features.close, features.dma200):
        points += 20
    if features.rs_nifty60 is not None and features.rs_nifty60 > 0:
        points += 20
        if features.rs_sector60 is not None and features.rs_sector60 < 0:
            points -= 10
            reasons.append("sector_rs_negative")
    elif features.rs_nifty60 is None:
        reasons.append("nifty_rs_unavailable")
    if features.slope60 is not None and features.slope60 > 0:
        points += 20
    return float(max(0.0, min(100.0, points)))


def _volume_component(features: FeatureSet, min_adtv: float, reasons: list[str]) -> float:
    if features.adtv20 is None:
        reasons.append("adtv_unavailable")
        return 0.0
    if features.adtv20 < min_adtv:
        reasons.append("adtv_below_floor")
        return 0.0
    rel = features.rel_volume20 if features.rel_volume20 is not None else 1.0
    if 1.0 <= rel <= 3.0:
        base = 80.0
    elif rel > 3.0:
        base = 60.0
        reasons.append("volume_climax")
    else:
        base = 45.0
    return base


def _credibility_component(item: ScoreInput, reasons: list[str]) -> float:
    if item.social_only or not item.sufficient_source:
        reasons.append("source_not_sufficient")
        return 0.0
    return float(SOURCE_CREDIBILITY.get(item.source_rank, 0))


def _payoff(item: ScoreInput) -> tuple[float | None, float | None, float | None, float | None]:
    features = item.features
    if features.atr14 is None or features.atr14 <= 0 or features.close <= 0:
        return None, None, None, None
    entry = features.close * (1.0 + item.drag_rate)
    stop = features.close - 2.0 * features.atr14
    if stop <= 0 or entry <= stop:
        return entry, stop, None, None
    target = entry + 2.0 * (entry - stop)
    gross = (target - entry) / entry
    # Round trip: variable costs on the way in and out, plus the entry drag already in `entry`,
    # plus exit drag on the target.
    cost = item.entry_cost_rate + item.exit_cost_rate + item.drag_rate
    net = gross - cost
    return entry, stop, gross, net


def _timing_component(features: FeatureSet, net: float | None, reasons: list[str]) -> float:
    if net is None:
        reasons.append("payoff_unavailable")
        return 0.0
    if net <= 0:
        reasons.append("costs_consume_edge")
        return 0.0
    score = 85.0 if net >= 0.04 else 70.0
    if features.dma20 and features.close / features.dma20 > 1.08:
        score -= 25
        reasons.append("extended_above_dma20")
    if features.gap_frequency60 is not None and features.gap_frequency60 > 0.15:
        score -= 15
        reasons.append("frequent_gaps")
    return float(max(0.0, min(100.0, score)))


def _state(total: float, item: ScoreInput, features: FeatureSet, net: float | None, reasons: list[str]) -> str:
    if item.stale:
        reasons.append("stale_market_data")
        return "DATA_REVIEW_REQUIRED"
    if item.event_type in AVOID_TYPES:
        reasons.append("mandatory_avoid_event")
        return "AVOID"
    if item.social_only or not item.sufficient_source:
        reasons.append("mandatory_source_failure")
        return "NO_TRADE"
    if item.restricted:
        reasons.append("restricted")
        return "NO_TRADE"
    if features.adtv20 is None or features.adtv20 < 50_000_000:
        reasons.append("mandatory_liquidity_failure")
        return "NO_TRADE"
    if net is None or net <= 0:
        reasons.append("mandatory_net_edge_failure")
        return "NO_TRADE"
    if not entries_allowed(item.regime):
        reasons.append(f"regime_{item.regime}")
        return "NO_TRADE"
    if total >= 80 and features.dma200 is not None:
        return "BUY_CANDIDATE"
    if total >= 65 or (total >= 80 and features.dma200 is None):
        if features.dma200 is None:
            reasons.append("watchlist_until_dma200")
        return "WATCHLIST"
    return "NO_TRADE"


def _above(left: float | None, right: float | None) -> bool:
    return left is not None and right is not None and left > right
