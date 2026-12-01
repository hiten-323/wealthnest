from datetime import date

import pytest

from setu.db.models import Order, Position, TradeLedger
from setu.db.session import init_db, make_engine, session_factory
from setu.execution.live_gate import LiveBrokerNotWired, LiveTradingDisabled
from setu.execution.paper import (
    BrokerTimeout,
    PaperBroker,
    ReplacementBlocked,
    release_kill_switch,
    trigger_kill_switch,
)
from setu.execution.stubs import KiteConnectStub
from setu.config import Settings


@pytest.fixture
def factory():
    engine = make_engine("sqlite:///:memory:")
    init_db(engine)
    return session_factory(engine)


def _bar():
    return {
        "SYM": {
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.5,
            "previous_close": 100.0,
            "previous_volume": 100_000,
        }
    }


def test_duplicate_client_order_does_not_create_a_second_order(factory):
    broker = PaperBroker(factory)
    first = broker.submit(
        client_order_id="cid-1", proposal_id=None, symbol="SYM", side="BUY", quantity=10,
        is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 21),
    )
    second = broker.submit(
        client_order_id="cid-1", proposal_id=None, symbol="SYM", side="BUY", quantity=10,
        is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 21),
    )
    assert first.id == second.id
    broker.match_session(date(2026, 10, 21), _bar())
    broker.match_session(date(2026, 10, 21), _bar())
    with factory() as session:
        assert session.query(Order).count() == 1
        assert session.query(TradeLedger).count() == 1
        fill = session.query(TradeLedger).one()
        assert fill.simulated is True
        assert fill.broker_confirmed is False


def test_timeout_blocks_replacement_until_lookup(factory):
    broker = PaperBroker(factory)
    broker.arm_timeout()
    with pytest.raises(BrokerTimeout):
        broker.submit(
            client_order_id="cid-timeout", proposal_id=7, symbol="SYM", side="BUY", quantity=10,
            is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 21),
        )
    found = broker.lookup("cid-timeout")
    assert found is not None and found.status == "UNKNOWN"
    with pytest.raises(ReplacementBlocked):
        broker.submit(
            client_order_id="cid-new", proposal_id=7, symbol="SYM", side="BUY", quantity=10,
            is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 21),
        )
    again = broker.submit(
        client_order_id="cid-timeout", proposal_id=7, symbol="SYM", side="BUY", quantity=10,
        is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 21),
    )
    assert again.status == "UNKNOWN"
    with factory() as session:
        assert session.query(Order).count() == 1


def test_restart_reconciles_the_same_position(factory):
    broker = PaperBroker(factory)
    broker.submit(
        client_order_id="cid-fill", proposal_id=None, symbol="SYM", side="BUY", quantity=10,
        is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 21), company_id="ISIN1", sector="Sector",
    )
    broker.match_session(date(2026, 10, 21), _bar())
    restarted = PaperBroker(factory)
    report = restarted.reconcile()
    assert report["ok"]
    with factory() as session:
        position = session.query(Position).filter_by(status="open").one()
        assert position.quantity == 10
        assert position.company_id == "ISIN1"


def test_ledger_mismatch_halts_new_entries(factory):
    broker = PaperBroker(factory)
    broker.submit(
        client_order_id="cid-fill", proposal_id=None, symbol="SYM", side="BUY", quantity=10,
        is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 21),
    )
    broker.match_session(date(2026, 10, 21), _bar())
    with factory() as session:
        position = session.query(Position).one()
        position.quantity = 3
        session.commit()
    report = broker.reconcile()
    assert not report["ok"]
    with pytest.raises(Exception):
        broker.submit(
            client_order_id="cid-after", proposal_id=None, symbol="SYM", side="BUY", quantity=1,
            is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 21),
        )


def test_kill_switch_cancels_entries_and_needs_a_token(factory):
    broker = PaperBroker(factory)
    broker.submit(
        client_order_id="pending", proposal_id=None, symbol="SYM", side="BUY", quantity=10,
        is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 22),
    )
    result = trigger_kill_switch(factory, broker)
    assert result["positions_liquidated"] is False
    assert "pending" in result["cancelled_entries"]
    rejected = broker.submit(
        client_order_id="after-kill", proposal_id=None, symbol="SYM", side="BUY", quantity=10,
        is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 22),
    )
    assert rejected.status == "REJECTED"
    with pytest.raises(PermissionError):
        release_kill_switch(factory, "nope", "secret")
    release_kill_switch(factory, "secret", "secret")
    allowed = broker.submit(
        client_order_id="after-release", proposal_id=None, symbol="SYM", side="BUY", quantity=10,
        is_entry=True, stop_price=95, scheduled_session=date(2026, 10, 22),
    )
    assert allowed.status == "PENDING"


def test_live_adapters_are_unwired():
    settings = Settings(trading_mode="paper", live_trading_enabled=False, operator_authorisation="")
    with pytest.raises(LiveTradingDisabled):
        KiteConnectStub(settings).place_order(symbol="RELIANCE", quantity=1)
    opened = Settings(
        trading_mode="live",
        live_trading_enabled=True,
        compliance_checklist_complete=True,
        operator_authorisation="real-token",
    )
    with pytest.raises(LiveBrokerNotWired):
        KiteConnectStub(opened).place_order(symbol="RELIANCE", quantity=1)
