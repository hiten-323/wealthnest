from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from setu.db.models import AuditLog, Order, Position, RiskEvent, SystemHealth, TradeLedger
from setu.execution.live_gate import assert_paper_runtime
from setu.strategy.costs import CostSchedule, trade_costs
from setu.timeutil import utcnow


class BrokerTimeout(RuntimeError):
    pass


class ReplacementBlocked(RuntimeError):
    pass


class BrokerHalted(RuntimeError):
    pass


@dataclass
class FillReport:
    client_order_id: str
    status: str
    filled_quantity: int
    price: float | None
    simulated: bool = True
    broker_confirmed: bool = False


class PaperBroker:
    """Simulated cash-equity broker.

    Fills are labelled simulated and are never reported as broker-confirmed.
    A lost submit response leaves the order UNKNOWN. A replacement is refused
    until lookup shows the earlier order is finished or was rejected.
    """

    name = "paper"

    def __init__(
        self,
        factory: sessionmaker[Session],
        trading_mode: str = "paper",
        live_trading_enabled: bool = False,
        schedule: CostSchedule | None = None,
        participation: float = 0.10,
        circuit_band: float = 0.20,
        price_tick: float = 0.05,
    ) -> None:
        assert_paper_runtime(trading_mode, live_trading_enabled)
        self.factory = factory
        self.schedule = schedule or CostSchedule()
        self.participation = participation
        self.circuit_band = circuit_band
        self.price_tick = price_tick
        self._timeout_armed = False
        self.halted = False
        self.symbol_meta: dict[str, tuple[str, str]] = {}
        self.stop_slippage_bps = 0.0
        self.force_reject_reason: str | None = None
        self._not_before: dict[str, date] = {}

    def arm_timeout(self) -> None:
        self._timeout_armed = True

    def submit(
        self,
        *,
        client_order_id: str,
        proposal_id: int | None,
        symbol: str,
        side: str,
        quantity: int,
        is_entry: bool,
        stop_price: float | None,
        scheduled_session: date | None,
        attempt: int = 1,
        instrument_id: int | None = None,
        company_id: str | None = None,
        sector: str | None = None,
    ) -> Order:
        if company_id:
            self.symbol_meta[symbol] = (company_id, sector or "")
        if self.halted and is_entry:
            raise BrokerHalted("broker halt: new entries are stopped until reconciliation")
        session = self.factory()
        try:
            self._reject_unresolved_replacement(session, proposal_id, client_order_id)
            existing = session.scalar(select(Order).where(Order.client_order_id == client_order_id))
            if existing is not None:
                session.commit()
                return existing
            if is_entry and _kill_switch(session):
                order = self._new_order(
                    session, client_order_id, proposal_id, symbol, side, quantity, is_entry,
                    stop_price, scheduled_session, attempt, instrument_id, "REJECTED", "kill_switch",
                )
                session.commit()
                return order
            order = self._new_order(
                session, client_order_id, proposal_id, symbol, side, quantity, is_entry,
                stop_price, scheduled_session, attempt, instrument_id, "PENDING", None,
            )
            if self._timeout_armed:
                self._timeout_armed = False
                order.status = "UNKNOWN"
                order.updated_at = utcnow()
                session.commit()
                raise BrokerTimeout(client_order_id)
            session.commit()
            return order
        except BrokerTimeout:
            raise
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def lookup(self, client_order_id: str) -> Order | None:
        session = self.factory()
        try:
            return session.scalar(select(Order).where(Order.client_order_id == client_order_id))
        finally:
            session.close()

    def defer(self, client_order_id: str, not_before: date) -> None:
        """Hold a paper order until `not_before`. The order is not sent to a venue."""
        self._not_before[client_order_id] = not_before

    def cancel(self, client_order_id: str, reason: str = "operator_cancel") -> str:
        session = self.factory()
        try:
            order = session.scalar(select(Order).where(Order.client_order_id == client_order_id))
            if order is None:
                raise KeyError(client_order_id)
            if order.status not in {"PENDING", "OPEN", "PARTIAL"}:
                raise ReplacementBlocked(f"Order {client_order_id} is {order.status} and cannot be cancelled.")
            order.status = "CANCELLED"
            order.rejection_reason = reason
            order.updated_at = utcnow()
            session.commit()
            return order.status
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def cancel_pending_entries(self) -> list[str]:
        session = self.factory()
        cancelled: list[str] = []
        try:
            rows = session.scalars(
                select(Order).where(Order.is_entry.is_(True), Order.status.in_(["PENDING", "OPEN", "PARTIAL"]))
            ).all()
            for order in rows:
                order.status = "CANCELLED"
                order.rejection_reason = "kill_switch_cancel_pending_entry"
                order.updated_at = utcnow()
                cancelled.append(order.client_order_id)
            session.commit()
            return cancelled
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def match_session(self, session_date: date, bars: dict[str, dict]) -> list[FillReport]:
        """Fill queued orders against a session bar.

        `bars[symbol]` uses the previous session's volume for the participation cap
        and the previous close for the circuit check, so the open print is not
        paired with a volume figure that is only known after the close.
        """
        session = self.factory()
        reports: list[FillReport] = []
        try:
            orders = session.scalars(
                select(Order).where(Order.status.in_(["PENDING", "OPEN", "PARTIAL"]))
            ).all()
            for order in orders:
                if order.scheduled_session and order.scheduled_session > session_date:
                    continue
                not_before = self._not_before.get(order.client_order_id)
                if not_before is not None and session_date < not_before:
                    continue
                bar = bars.get(order.symbol)
                if not bar:
                    continue
                report = self._match_one(session, order, bar)
                if report:
                    reports.append(report)
            session.commit()
            return reports
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def reconcile(self) -> dict[str, object]:
        session = self.factory()
        try:
            mismatches = []
            ledger = session.scalars(select(TradeLedger)).all()
            net: dict[str, int] = {}
            for row in ledger:
                sign = 1 if row.side == "BUY" else -1
                net[row.symbol] = net.get(row.symbol, 0) + sign * row.quantity
            positions = session.scalars(select(Position).where(Position.status == "open")).all()
            seen = set()
            for position in positions:
                seen.add(position.symbol)
                expected = net.get(position.symbol, 0)
                if expected != position.quantity:
                    mismatches.append(
                        {"symbol": position.symbol, "position_qty": position.quantity, "ledger_qty": expected}
                    )
            for symbol, qty in net.items():
                if qty > 0 and symbol not in seen:
                    mismatches.append({"symbol": symbol, "position_qty": 0, "ledger_qty": qty})
            unknown = session.scalars(select(Order).where(Order.status == "UNKNOWN")).all()
            if mismatches:
                self.halted = True
                session.add(RiskEvent(kind="RECONCILE_MISMATCH", authorised=False, reasons=["position_ledger_mismatch"], detail={"mismatches": mismatches}))
                session.add(AuditLog(action="reconcile_mismatch", detail={"mismatches": mismatches}))
            else:
                session.add(AuditLog(action="reconcile_ok", detail={"open_symbols": sorted(seen), "unknown_orders": len(unknown)}))
            session.commit()
            return {"ok": not mismatches, "mismatches": mismatches, "unknown_orders": [row.client_order_id for row in unknown]}
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def _match_one(self, session: Session, order: Order, bar: dict) -> FillReport | None:
        previous_close = float(bar["previous_close"])
        open_ = float(bar["open"])
        if previous_close > 0 and abs(open_ / previous_close - 1.0) > self.circuit_band:
            order.status = "REJECTED"
            order.rejection_reason = "circuit_limit"
            order.updated_at = utcnow()
            return FillReport(order.client_order_id, order.status, 0, None)
        if self.force_reject_reason and order.filled_quantity == 0:
            order.status = "REJECTED"
            order.rejection_reason = self.force_reject_reason
            self.force_reject_reason = None
            order.updated_at = utcnow()
            return FillReport(order.client_order_id, order.status, 0, None)
        prev_volume = float(bar.get("previous_volume") or 0)
        room = int(prev_volume * self.participation)
        remaining = order.quantity - order.filled_quantity
        fill_qty = min(remaining, room)
        if fill_qty < 1:
            if order.filled_quantity > 0:
                return None
            order.status = "REJECTED"
            order.rejection_reason = "participation_cap"
            order.updated_at = utcnow()
            return FillReport(order.client_order_id, order.status, 0, None)
        gapped_stop = (
            self.stop_slippage_bps > 0
            and order.side == "SELL"
            and order.stop_price is not None
            and open_ < float(order.stop_price)
        )
        if gapped_stop:
            raw = open_ * (1 - self.stop_slippage_bps / 10_000.0)
        else:
            drag = (self.schedule.half_spread_bps + self.schedule.slippage_bps) / 10_000.0
            raw = open_ * (1 + drag) if order.side == "BUY" else open_ * (1 - drag)
        price = _round_tick(raw, self.price_tick)
        costs = trade_costs(order.side, price * fill_qty, "NSE", self.schedule)
        pnl = None
        if order.side == "SELL":
            pnl = _realised(session, order.symbol, fill_qty, price, costs.total)
        session.add(
            TradeLedger(
                order_id=order.id,
                symbol=order.symbol,
                side=order.side,
                quantity=fill_qty,
                price=price,
                costs=costs.to_dict(),
                cost_total=round(costs.total, 4),
                realised_pnl=None if pnl is None else round(pnl, 4),
                traded_at=utcnow(),
                simulated=True,
                broker_confirmed=False,
                note="SIMULATED fill from the paper broker. Not broker-confirmed.",
            )
        )
        order.filled_quantity += fill_qty
        order.status = "FILLED" if order.filled_quantity >= order.quantity else "PARTIAL"
        order.updated_at = utcnow()
        _apply_position(session, order, fill_qty, price, self.symbol_meta)
        return FillReport(order.client_order_id, order.status, fill_qty, price)

    def _reject_unresolved_replacement(self, session: Session, proposal_id: int | None, client_order_id: str) -> None:
        if proposal_id is None:
            return
        rows = session.scalars(select(Order).where(Order.proposal_id == proposal_id)).all()
        for order in rows:
            if order.client_order_id == client_order_id:
                continue
            if order.status == "UNKNOWN":
                raise ReplacementBlocked(
                    f"Order {order.client_order_id} is UNKNOWN. Look it up before any replacement."
                )
            if order.status in {"PENDING", "OPEN", "PARTIAL", "FILLED"}:
                raise ReplacementBlocked(f"Order {order.client_order_id} is still {order.status}.")

    def _new_order(self, session, client_order_id, proposal_id, symbol, side, quantity, is_entry, stop_price, scheduled_session, attempt, instrument_id, status, reason) -> Order:
        order = Order(
            client_order_id=client_order_id,
            proposal_id=proposal_id,
            instrument_id=instrument_id,
            symbol=symbol,
            side=side,
            quantity=quantity,
            filled_quantity=0,
            is_entry=is_entry,
            status=status,
            broker=self.name,
            simulated=True,
            attempt=attempt,
            stop_price=stop_price,
            rejection_reason=reason,
            scheduled_session=scheduled_session,
        )
        session.add(order)
        session.flush()
        return order


def apply_share_factor(factory: sessionmaker[Session], symbol: str, factor: float, kind: str) -> dict[str, object]:
    """Apply a split or bonus to an open paper position.

    Quantity stays in whole shares. A fractional remainder is not paid out as cash.
    Average price and the stop are divided by the same factor. Nothing is sent to a broker.
    """
    if factor <= 0:
        raise ValueError("factor must be positive")
    if kind not in {"split", "bonus"}:
        raise ValueError("kind must be split or bonus")
    session = factory()
    try:
        position = session.scalar(select(Position).where(Position.symbol == symbol, Position.status == "open"))
        if position is None:
            return {"applied": False, "reason": "no_open_position", "symbol": symbol}
        old_qty = int(position.quantity)
        new_qty = int(math.floor(old_qty * factor + 1e-9))
        residual = old_qty * factor - new_qty
        if new_qty < 1:
            return {"applied": False, "reason": "quantity_rounded_to_zero", "symbol": symbol, "residual_shares": residual}
        position.avg_price = position.avg_price / factor
        if position.stop:
            position.stop = position.stop / factor
        position.quantity = new_qty
        session.add(
            AuditLog(
                action="corporate_action",
                detail={
                    "symbol": symbol,
                    "kind": kind,
                    "factor": factor,
                    "old_qty": old_qty,
                    "new_qty": new_qty,
                    "residual_shares_not_cashed": residual,
                    "simulated": True,
                },
            )
        )
        session.commit()
        return {
            "applied": True,
            "symbol": symbol,
            "kind": kind,
            "old_qty": old_qty,
            "new_qty": new_qty,
            "avg_price": position.avg_price,
            "stop": position.stop,
            "residual_shares_not_cashed": residual,
            "simulated": True,
        }
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def trigger_kill_switch(factory: sessionmaker[Session], broker: PaperBroker) -> dict[str, object]:
    session = factory()
    try:
        session.add(SystemHealth(component="kill_switch", status="on", detail="New entries blocked. Positions kept. Pending entries cancelled."))
        session.add(RiskEvent(kind="KILL_SWITCH_ON", authorised=False, reasons=["operator_emergency_stop"], detail={}))
        session.add(AuditLog(action="kill_switch_on", detail={"liquidation": False}))
        session.commit()
    finally:
        session.close()
    cancelled = broker.cancel_pending_entries()
    return {"kill_switch": True, "cancelled_entries": cancelled, "positions_liquidated": False}


def release_kill_switch(factory: sessionmaker[Session], token: str, expected: str) -> None:
    if not expected or token != expected or token == "replace-me":
        raise PermissionError("Kill switch release requires the configured operator authorisation.")
    session = factory()
    try:
        session.add(SystemHealth(component="kill_switch", status="off", detail="Re-authorised by operator token."))
        session.add(RiskEvent(kind="KILL_SWITCH_OFF", authorised=True, reasons=["operator_reauthorised"], detail={}))
        session.add(AuditLog(action="kill_switch_off", actor="operator", detail={}))
        session.commit()
    finally:
        session.close()


def kill_switch_engaged(factory: sessionmaker[Session]) -> bool:
    session = factory()
    try:
        return _kill_switch(session)
    finally:
        session.close()


def _kill_switch(session: Session) -> bool:
    row = session.scalar(select(SystemHealth).where(SystemHealth.component == "kill_switch").order_by(SystemHealth.id.desc()))
    return row is not None and row.status == "on"


def _round_tick(price: float, tick: float) -> float:
    if tick <= 0:
        return round(price, 2)
    steps = round(price / tick)
    return round(steps * tick, 2)


def _apply_position(session: Session, order: Order, qty: int, price: float, symbol_meta: dict[str, tuple[str, str]]) -> None:
    position = session.scalar(select(Position).where(Position.symbol == order.symbol, Position.status == "open"))
    if order.side == "BUY":
        if position is None:
            company_id, sector = symbol_meta.get(order.symbol, (order.symbol, ""))
            session.add(
                Position(
                    instrument_id=order.instrument_id,
                    symbol=order.symbol,
                    company_id=company_id,
                    sector=sector,
                    quantity=qty,
                    avg_price=price,
                    stop=order.stop_price,
                    status="open",
                    opened_at=utcnow(),
                    simulated=True,
                )
            )
        else:
            total = position.quantity + qty
            position.avg_price = (position.avg_price * position.quantity + price * qty) / total
            position.quantity = total
            if order.stop_price:
                position.stop = order.stop_price
    elif position is not None:
        position.quantity -= qty
        if position.quantity <= 0:
            position.quantity = 0
            position.status = "closed"
            position.closed_at = utcnow()


def _realised(session: Session, symbol: str, qty: int, price: float, sell_costs: float) -> float:
    position = session.scalar(select(Position).where(Position.symbol == symbol, Position.status == "open"))
    avg = position.avg_price if position else price
    return (price - avg) * qty - sell_costs
