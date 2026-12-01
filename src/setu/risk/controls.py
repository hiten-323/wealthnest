"""Operational checks that sit beside the position sizer.

A breach cancels eligible pending entries, blocks new entries, and reconciles.
It does not liquidate an open position.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session, sessionmaker

from setu.execution.paper import PaperBroker, trigger_kill_switch


@dataclass
class ApiFailureSwitch:
    """Engage after repeated API failures. One success clears the streak."""

    limit: int = 3
    consecutive: int = 0
    engaged: bool = False

    def record_success(self) -> None:
        self.consecutive = 0

    def record_failure(self) -> bool:
        self.consecutive += 1
        if self.consecutive >= self.limit:
            self.engaged = True
        return self.engaged


@dataclass
class OrderRateLimiter:
    """Local cap, deliberately under the exchange 10-order-per-second threshold.

    The second is the caller's clock bucket. This process does not send orders.
    """

    max_per_second: int = 2
    counts: dict[int, int] = field(default_factory=dict)

    def allow(self, second: int) -> bool:
        used = self.counts.get(second, 0)
        if used >= self.max_per_second:
            return False
        self.counts[second] = used + 1
        return True


def quote_problems(
    *,
    bid: float | None,
    ask: float | None,
    reference: float | None,
    max_spread: float = 0.01,
    max_move: float = 0.10,
) -> list[str]:
    """Reject a missing, crossed, wide, or jumped quote. A missing quote is not a fill."""
    if bid is None or ask is None or reference is None:
        return ["quote_missing"]
    if bid <= 0 or ask <= 0 or reference <= 0 or ask < bid:
        return ["abnormal_quote"]
    reasons: list[str] = []
    if (ask - bid) / reference > max_spread:
        reasons.append("spread_too_wide")
    mid = (ask + bid) / 2.0
    if abs(mid / reference - 1.0) > max_move:
        reasons.append("abnormal_price")
    return reasons


def breach(
    factory: sessionmaker[Session],
    broker: PaperBroker,
    *,
    reason: str,
) -> dict[str, object]:
    """Cancel pending entries and reconcile. Open positions stay open."""
    stopped = trigger_kill_switch(factory, broker)
    report = broker.reconcile()
    stopped["reason"] = reason
    stopped["reconcile_ok"] = report["ok"]
    stopped["positions_liquidated"] = False
    return stopped
