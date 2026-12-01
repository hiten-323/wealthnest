"""Pre-market, intraday, and post-close checks. None of them place an order."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from setu.config import Settings, validate_settings
from setu.db.models import SystemHealth
from setu.execution.live_gate import assert_paper_runtime
from setu.research.enablement import load_enabled_candidates
from setu.strategy.registry import REGISTRY, entries_open
from setu.timeutil import MARKET_CLOSE, MARKET_OPEN, as_ist


def phase_for(moment: datetime) -> str:
    clock = as_ist(moment).time()
    if clock < MARKET_OPEN:
        return "pre_market"
    if clock <= MARKET_CLOSE:
        return "intraday"
    return "post_close"


def run_phase(
    phase: str,
    settings: Settings,
    factory: sessionmaker[Session] | None = None,
    *,
    regime: str | None = None,
    quote_problems: list[str] | None = None,
    api_failures: int = 0,
) -> dict:
    """Record the phase. `regime` is supplied by the caller from a real classifier run.

    A missing regime stays unknown. This function does not download a price.
    """
    assert_paper_runtime(settings.trading_mode, settings.live_trading_enabled)
    if phase not in {"pre_market", "intraday", "post_close"}:
        raise ValueError("phase must be pre_market, intraday, or post_close")
    enabled = sorted(load_enabled_candidates())
    open_letters = () if regime is None else entries_open(regime)
    report = {
        "phase": phase,
        "orders_sent": 0,
        "live_order": False,
        "simulated": True,
        "trading_mode": settings.trading_mode,
        "config_issues": validate_settings(settings),
        "stock_strategies_enabled": enabled,
        "regime": regime,
        "registry_entries_open": list(open_letters),
        "registry": [
            {
                "letter": spec.letter,
                "name": spec.name,
                "implemented": spec.implemented,
                "paper_enabled": spec.paper_enabled,
            }
            for spec in REGISTRY
        ],
        "quote_problems": list(quote_problems or []),
        "api_failures": api_failures,
        "action": _action(phase, enabled, quote_problems or [], api_failures),
    }
    if factory is not None:
        session = factory()
        try:
            session.add(SystemHealth(component=f"cycle_{phase}", status="ok", detail=report["action"]))
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
    return report


def _action(phase: str, enabled: list[str], problems: list[str], api_failures: int) -> str:
    if problems or api_failures >= 3:
        return "NO_TRADE"
    if phase == "pre_market":
        return "NO_TRADE" if not enabled else "REVIEW_ONLY"
    if phase == "intraday":
        return "NO_TRADE"
    return "RECONCILE_ONLY" if not enabled else "RECONCILE_AND_REPORT"
