from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from setu.config import Settings
from setu.db.session import init_db, make_engine, session_factory
from setu.events.questionnaire import QUESTIONS, event_record
from setu.execution.live_gate import LiveBrokerNotWired, LiveTradingDisabled
from setu.execution.paper import PaperBroker
from setu.execution.stubs import DhanStub
from setu.jobs.cycle import phase_for, run_phase
from setu.records.decision import RECORD_FIELDS, build_decision, store_decision
from setu.research.capital_economics import VERDICT, assess
from setu.research.projection import default_scenarios, project_scenario
from setu.risk.controls import ApiFailureSwitch, OrderRateLimiter, breach, quote_problems
from setu.strategy.candidates import trials
from setu.strategy.mean_reversion import mean_reversion_state
from setu.strategy.registry import entries_open, regime_allows


@pytest.fixture
def factory():
    from setu.db.session import init_db, make_engine, session_factory

    engine = make_engine("sqlite:///:memory:")
    init_db(engine)
    return session_factory(engine)


def test_decision_record_keeps_a_no_trade_and_rejects_a_made_up_probability():
    payload = build_decision(
        record_id="rec-1",
        decision="NO_TRADE",
        instrument="RELIANCE",
        strategy_id="A",
        strategy_version="registry-v1",
        config_digest="abc",
        evidence_for=["close above average"],
        evidence_against=["gate closed"],
        rejection_reasons=["stock_gate_closed"],
        data_label="UNAVAILABLE",
    )
    assert set(RECORD_FIELDS) <= set(payload)
    assert payload["live_order"] is False
    assert payload["calibrated_probability"] is None
    with pytest.raises(ValueError):
        build_decision(
            record_id="rec-2",
            decision="NO_TRADE",
            instrument="RELIANCE",
            strategy_id="A",
            strategy_version="registry-v1",
            config_digest="abc",
            evidence_for=[],
            evidence_against=[],
            rejection_reasons=["stock_gate_closed"],
            calibrated_probability=0.8,
        )


def test_decision_record_persists():
    engine = make_engine("sqlite:///:memory:")
    init_db(engine)
    factory = session_factory(engine)
    payload = build_decision(
        record_id="rec-trade",
        decision="TRADE",
        instrument="SYM",
        strategy_id="C",
        strategy_version="mean-reversion-v1",
        config_digest="digest",
        evidence_for=["range regime", "two ATR below the mean"],
        evidence_against=[],
        quantity=1,
        entry=90.0,
        stop=85.0,
        gross_expected=None,
        costs_expected=None,
        net_expected=None,
        data_label="UNAVAILABLE",
    )
    with factory() as session:
        row = store_decision(session, payload)
        session.commit()
        assert row.decision == "TRADE"
        assert row.payload["quantity"] == 1


def test_event_record_answers_ten_questions_and_leaves_priced_in_unknown():
    record = event_record(
        what="Board approved a buyback.",
        when_first_public=None,
        primary_source="NSE filing",
        is_new=None,
        materiality="not measured",
        horizon="unknown",
        contradicting_evidence="none on file",
        invalidation="filing withdrawn",
        data_label="FACT",
    )
    assert all(name in record for name in QUESTIONS)
    assert record["priced_in"] == "unknown"
    assert record["confidence"] is None
    with pytest.raises(ValueError):
        event_record(
            what="x",
            when_first_public=None,
            primary_source="NSE",
            is_new=True,
            materiality="n/a",
            horizon="n/a",
            contradicting_evidence="n/a",
            invalidation="n/a",
            priced_in="yes",
        )


def test_registry_is_gated_by_regime_and_does_not_add_a_trial():
    assert trials() == 7
    assert entries_open("range") == ("C", "D", "E")
    assert "A" in entries_open("strong_up")
    assert "C" not in entries_open("strong_up")
    assert regime_allows("G", "range") is False
    assert regime_allows("F", "range") is False
    assert all(letter != "G" for letter in entries_open("weak_up"))


def test_mean_reversion_fires_only_on_a_deep_dip():
    high = [101.0] * 20
    low = [99.0] * 20
    close = [100.0] * 20
    assert mean_reversion_state(high, low, close) == "none"
    high.append(91.0)
    low.append(89.0)
    close.append(90.0)
    assert mean_reversion_state(high, low, close) == "entry"


def test_api_failure_rate_limit_and_spread_checks():
    switch = ApiFailureSwitch(limit=3)
    assert switch.record_failure() is False
    assert switch.record_failure() is False
    assert switch.record_failure() is True
    switch.record_success()
    assert switch.consecutive == 0
    assert switch.engaged is True
    limiter = OrderRateLimiter(max_per_second=2)
    assert limiter.allow(1) is True
    assert limiter.allow(1) is True
    assert limiter.allow(1) is False
    assert quote_problems(bid=None, ask=100.0, reference=100.0) == ["quote_missing"]
    assert "spread_too_wide" in quote_problems(bid=99.0, ask=102.0, reference=100.0)
    assert "abnormal_price" in quote_problems(bid=120.0, ask=121.0, reference=100.0)


def test_breach_cancels_pending_and_does_not_liquidate():
    engine = make_engine("sqlite:///:memory:")
    init_db(engine)
    factory = session_factory(engine)
    broker = PaperBroker(factory)
    broker.submit(
        client_order_id="pend",
        proposal_id=None,
        symbol="SYM",
        side="BUY",
        quantity=1,
        is_entry=True,
        stop_price=90.0,
        scheduled_session=date(2026, 10, 21),
    )
    result = breach(factory, broker, reason="api_failures")
    assert result["positions_liquidated"] is False
    assert "pend" in result["cancelled_entries"]


def test_paper_partial_delay_reject_cancel_and_stop_slippage():
    engine = make_engine("sqlite:///:memory:")
    init_db(engine)
    factory = session_factory(engine)
    broker = PaperBroker(factory)
    broker.submit(
        client_order_id="part",
        proposal_id=None,
        symbol="SYM",
        side="BUY",
        quantity=4,
        is_entry=True,
        stop_price=90.0,
        scheduled_session=date(2026, 10, 21),
    )
    thin = {
        "SYM": {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "previous_close": 100.0, "previous_volume": 15}
    }
    first = broker.match_session(date(2026, 10, 21), thin)
    assert first[0].status == "PARTIAL"
    assert first[0].filled_quantity == 1
    full = {
        "SYM": {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "previous_close": 100.0, "previous_volume": 100_000}
    }
    second = broker.match_session(date(2026, 10, 21), full)
    assert second[0].status == "FILLED"

    broker.submit(
        client_order_id="later",
        proposal_id=None,
        symbol="SYM",
        side="SELL",
        quantity=4,
        is_entry=False,
        stop_price=100.0,
        scheduled_session=date(2026, 10, 21),
    )
    broker.defer("later", date(2026, 10, 23))
    assert broker.match_session(date(2026, 10, 22), full) == []
    broker.cancel("later")
    assert broker.lookup("later").status == "CANCELLED"

    broker.force_reject_reason = "exchange_reject"
    broker.submit(
        client_order_id="rej",
        proposal_id=None,
        symbol="SYM",
        side="SELL",
        quantity=4,
        is_entry=False,
        stop_price=95.0,
        scheduled_session=date(2026, 10, 21),
    )
    rejected = broker.match_session(date(2026, 10, 21), full)
    assert rejected[0].status == "REJECTED"

    broker.stop_slippage_bps = 100.0
    broker.submit(
        client_order_id="stop",
        proposal_id=None,
        symbol="SYM",
        side="SELL",
        quantity=4,
        is_entry=False,
        stop_price=100.0,
        scheduled_session=date(2026, 10, 21),
    )
    gapped = {
        "SYM": {"open": 90.0, "high": 91.0, "low": 89.0, "close": 90.0, "previous_close": 100.0, "previous_volume": 100_000}
    }
    slipped = broker.match_session(date(2026, 10, 21), gapped)
    assert slipped[0].price == 89.1


def test_projection_is_labelled_and_flat_cash_misses_one_lakh():
    flat = project_scenario(default_scenarios()[0])
    assert flat["label"] == "SCENARIO"
    assert flat["milestones"]["1L"]["paths_reached"] == 0
    contributed = project_scenario(default_scenarios()[1])
    assert contributed["milestones"]["1L"]["fraction_reached"] == 1.0


def test_five_hundred_rupee_verdict_is_exact():
    report = assess()
    assert report["verdict"] == VERDICT
    assert report["live_orders"] is False
    assert report["risk_budget"] == pytest.approx(1.25)
    assert report["notional_cap"] == pytest.approx(75.0)
    for row in report["brokers"].values():
        assert row["dp_exceeds_daily_loss_limit"] is True
        assert row["round_trip_exceeds_risk_budget"] is True


def test_cycle_sends_nothing_and_live_mode_is_refused():
    settings = Settings(trading_mode="paper", live_trading_enabled=False, starting_equity=500)
    report = run_phase("pre_market", settings, regime="range")
    assert report["orders_sent"] == 0
    assert report["live_order"] is False
    assert report["action"] == "NO_TRADE"
    ist = ZoneInfo("Asia/Kolkata")
    assert phase_for(datetime(2026, 10, 22, 8, 0, tzinfo=ist)) == "pre_market"
    assert phase_for(datetime(2026, 10, 22, 10, 0, tzinfo=ist)) == "intraday"
    assert phase_for(datetime(2026, 10, 22, 16, 0, tzinfo=ist)) == "post_close"
    with pytest.raises(LiveTradingDisabled):
        run_phase("intraday", Settings(trading_mode="live", live_trading_enabled=True))


def test_cycle_page_states_that_live_is_off(tmp_path):
    from fastapi.testclient import TestClient

    from setu.monitoring.app import create_app

    settings = Settings(
        trading_mode="paper",
        live_trading_enabled=False,
        starting_equity=500,
        database_url=f"sqlite:///{tmp_path}/cycle.db",
        dashboard_username="operator",
        dashboard_password="desk-password",
    )
    page = TestClient(create_app(settings)).get("/cycle", auth=("operator", "desk-password"))
    assert page.status_code == 200
    assert "Daily cycle" in page.text
    assert ">off<" in page.text


def test_dhan_adapter_is_a_stub():
    settings = Settings(trading_mode="paper", live_trading_enabled=False)
    with pytest.raises(LiveTradingDisabled):
        DhanStub(settings).place_order(symbol="INFY", quantity=1)
    opened = Settings(
        trading_mode="live",
        live_trading_enabled=True,
        compliance_checklist_complete=True,
        operator_authorisation="real-token",
    )
    with pytest.raises(LiveBrokerNotWired):
        DhanStub(opened).place_order(symbol="INFY", quantity=1)


def test_market_paper_refuses_a_start_above_500(tmp_path):
    from setu.data.fixture_book import demo_fixture
    from setu.jobs.session import run_paper_session

    book = demo_fixture()
    settings = Settings(
        database_url=f"sqlite:///{tmp_path}/paper.db",
        trading_mode="paper",
        live_trading_enabled=False,
        ai_provider="disabled",
        starting_equity=1000,
    )
    summary = run_paper_session(
        settings,
        bars=book["bars"],
        benchmark=book["benchmark"],
        events=book["events"],
        meta=book["meta"],
        asof=book["asof"],
        data_label="MARKET",
        enabled_strategies={"material_order"},
    )
    assert "capital_outside_band" in summary["failures"]
    assert summary["orders"] == []


def test_value_screen_needs_more_than_profit_and_stays_off():
    from setu.strategy.quality import FinancialView
    from setu.strategy.value_screen import value_screen

    view = FinancialView(
        net_profit=10.0,
        operating_profit=12.0,
        revenue_growth=0.1,
        eps=8.0,
        operating_cash_flow=9.0,
        ttm_revenue=100.0,
        debt=20.0,
        published_at="2021-05-01T00:00:00+05:30",
        source_url="fixture://statement",
    )
    passed = value_screen(view, price=100.0, governance=[])
    assert passed["pass"] is True
    assert passed["paper_enabled"] is False
    assert passed["earnings_yield"] == pytest.approx(0.08)
    cheap = value_screen(view, price=400.0, governance=[])
    assert cheap["pass"] is False
    assert "earnings_yield_below_4pct" in cheap["reasons"]
    pledged = value_screen(view, price=100.0, governance=["pledge"])
    assert "pledge_disclosed" in pledged["reasons"]
    missing = value_screen(view, price=100.0, governance=None)
    assert "governance_not_supplied" in missing["reasons"]
    assert missing["ratings_feed"] == "absent"


def test_feed_catalogue_names_every_blocker():
    from setu.data.feed_catalogue import blocked_feeds, catalogue_problems, held_feeds

    assert catalogue_problems() == []
    assert held_feeds()
    blocked = {feed.feed_id: feed.blocker for feed in blocked_feeds()}
    assert "HTTP 403" in blocked["bse_bulk"]
    assert "Access Denied" in blocked["bse_announcements"]
    assert "No intraday subscription" in blocked["intraday"]
    assert "not subscribed" in blocked["broker_market_data"]
    assert "nse_announcements" not in blocked
    assert "nse_delivery" not in blocked


def test_split_changes_paper_quantity_and_does_not_invent_cash(factory):
    from setu.execution.paper import apply_share_factor

    broker = PaperBroker(factory)
    broker.submit(
        client_order_id="buy",
        proposal_id=None,
        symbol="SYM",
        side="BUY",
        quantity=4,
        is_entry=True,
        stop_price=90.0,
        scheduled_session=date(2026, 10, 21),
    )
    broker.match_session(date(2026, 10, 21), _spec_bar())
    applied = apply_share_factor(factory, "SYM", 2.0, "split")
    assert applied["applied"] is True
    assert applied["new_qty"] == 8
    assert applied["stop"] == pytest.approx(45.0)
    assert applied["residual_shares_not_cashed"] == 0
    odd = apply_share_factor(factory, "SYM", 1.2, "bonus")
    assert odd["new_qty"] == 9
    assert odd["residual_shares_not_cashed"] == pytest.approx(0.6)


def test_paper_entry_is_within_one_tick_of_the_backtest_drag(factory):
    from setu.strategy.costs import CostSchedule, execution_drag_rate

    schedule = CostSchedule()
    broker = PaperBroker(factory, schedule=schedule)
    broker.submit(
        client_order_id="drag",
        proposal_id=None,
        symbol="SYM",
        side="BUY",
        quantity=1,
        is_entry=True,
        stop_price=90.0,
        scheduled_session=date(2026, 10, 21),
    )
    report = broker.match_session(date(2026, 10, 21), _spec_bar())[0]
    backtest_price = 100.0 * (1 + execution_drag_rate(schedule))
    assert abs(report.price - backtest_price) <= broker.price_tick


def test_cycle_phase_walks_a_trading_week():
    ist = ZoneInfo("Asia/Kolkata")
    expected = []
    for day in (19, 21, 22, 23):
        for hour, phase in ((8, "pre_market"), (11, "intraday"), (16, "post_close")):
            moment = datetime(2026, 10, day, hour, 0, tzinfo=ist)
            assert phase_for(moment) == phase
            expected.append(phase)
    assert expected[0] == "pre_market" and expected[-1] == "post_close"
    settings = Settings(trading_mode="paper", live_trading_enabled=False, starting_equity=500)
    for phase in ("pre_market", "intraday", "post_close"):
        assert run_phase(phase, settings)["orders_sent"] == 0


def test_disclosure_row_keeps_priced_in_unknown():
    from setu.events.questionnaire import label_disclosure

    record = label_disclosure(
        {
            "symbol": "SUNPHARMA",
            "personCategory": "Employees/Designated Employees",
            "acqMode": "ESOP",
            "tdpTransactionType": "ESOP/ESOS/ESPS",
            "secType": "Equity Shares",
            "date": "31-Dec-2015 19:15",
            "xbrl": None,
        }
    )
    assert record["priced_in"] == "unknown"
    assert record["is_new"] is None
    assert record["data_label"] == "FACT"
    assert "SUNPHARMA" in record["what"]


def test_mean_reversion_census_is_not_an_enablement_trial(tmp_path):
    import pandas as pd

    from setu.jobs.mean_reversion_census import census, load_and_count

    missing = load_and_count(tmp_path / "panel.pkl", tmp_path / "nifty.pkl")
    assert missing["label"] == "BLOCKED"
    assert missing["gate_files_written"] is False
    days = pd.bdate_range("2016-01-04", periods=30)
    nifty = pd.DataFrame(
        {"open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0, "volume": 1.0},
        index=days,
    )
    close = [100.0] * 29 + [10.0]
    panel = pd.DataFrame(
        {
            "symbol": ["SYM"] * 30,
            "series": ["EQ"] * 30,
            "high": close,
            "low": close,
            "close": close,
            "date": list(days.date),
        }
    )
    counted = census(panel, nifty)
    assert counted["label"] == "CENSUS_NOT_AN_ENABLEMENT_TRIAL"
    assert counted["hurdles_applied"] is False
    assert counted["paper_enabled"] is False
    assert counted["gate_files_written"] is False
    assert counted["entry_signals"] >= 1


def test_stock_gate_files_stay_empty():
    import json
    from pathlib import Path

    from setu.research.enablement import load_enabled_candidates
    from setu.strategy.registry import REGISTRY

    root = Path("artifacts")
    for name in (
        "strategy_gate.json",
        "strategy_gate_confluence_enabled.json",
        "strategy_gate_institutional_enabled.json",
        "strategy_gate_round3.json",
    ):
        payload = json.loads((root / name).read_text(encoding="utf-8"))
        assert payload["enabled"] == []
    assert load_enabled_candidates() == set()
    assert all(spec.paper_enabled is False for spec in REGISTRY)


def _spec_bar():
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
