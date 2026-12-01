"""WealthNest direct-plan paper book. Fixture numbers are labelled FIXTURE and are not market data."""

from datetime import date, datetime

import pytest

from setu.config import Settings, validate_settings
from setu.data.amfi import parse_nav_history
from setu.data.calendar import calendar_covers, expected_last_session, is_trading_day
from setu.db.models import AuditLog, MfDecision, SystemHealth
from setu.db.session import init_db, make_engine, session_factory
from setu.jobs.backup import backup_database
from setu.jobs.mf_paper import FetchError, MarketView, MfState, load_market, paper_step, run_daily
from setu.jobs.scheduler import start_scheduler
from setu.monitoring.app import create_app
from setu.research.enablement import load_enabled_candidates
from setu.strategy.candidates import trials
from setu.strategy.mf_trend import (
    INDEX_SCHEME,
    LIQUID_SCHEME,
    STAMP_DUTY_RATE,
    check_mf_capital,
    trend_signal,
)
from setu.timeutil import IST
from fastapi.testclient import TestClient


def test_nifty_frame_reads_the_ticker_level():
    import pandas as pd

    from setu.jobs.mf_paper import _nifty_frame

    index = pd.to_datetime(["2026-10-19"])
    columns = pd.MultiIndex.from_product([["Open", "High", "Low", "Close", "Volume"], ["^NSEI"]])
    downloaded = pd.DataFrame([[23000, 23200, 22800, 22888.5, 1000]], index=index, columns=columns)
    frame = _nifty_frame(downloaded)
    assert frame.loc[date(2026, 10, 19), "close"] == 22888.5


def test_signal_boundaries():
    assert trend_signal(101, 100) == "index"
    assert trend_signal(100, 100) == "liquid"
    assert trend_signal(99, 100) == "liquid"
    with pytest.raises(ValueError):
        trend_signal(0, 100)
    with pytest.raises(ValueError):
        trend_signal(100, float("nan"))


def test_parse_nav_history_both_layouts():
    text = "\n".join(
        [
            "Scheme Code;Scheme Name;Net Asset Value",
            "119063;HDFC Nifty 50 Index Fund;Direct Plan;Growth;INF179K01WM1;INF179K01WM1;51.3793;01-Jan-2013",
            "103734;INF082J01150;-;Quantum Liquid Fund;Direct Plan;Growth;37.9412;20-Oct-2026",
            "999999;INF000000000;-;Other Fund;Direct Plan;Growth;10;20-Oct-2026",
            "103734;INF082J01150;-;Quantum Liquid Fund;Direct Plan;Growth;0;21-Oct-2026",
            "not a row",
        ]
    )
    rows = parse_nav_history(text, {119063, 103734})
    assert rows == [
        {"scheme": 119063, "day": date(2013, 1, 1), "nav": 51.3793},
        {"scheme": 103734, "day": date(2026, 10, 20), "nav": 37.9412},
    ]


def test_holiday_and_calendar_gap():
    assert is_trading_day(date(2026, 10, 19))
    assert not is_trading_day(date(2026, 10, 20))
    holiday = datetime(2026, 10, 20, 12, 24, tzinfo=IST)
    assert expected_last_session(holiday) == date(2026, 10, 19)
    before_close = datetime(2026, 10, 19, 10, 0, tzinfo=IST)
    assert expected_last_session(before_close) == date(2026, 10, 16)
    assert calendar_covers(date(2026, 10, 20))
    assert not calendar_covers(date(2024, 6, 3))
    assert not calendar_covers(date(2027, 1, 4))
    result = paper_step(_fresh(), _good(calendar_covers=False))
    assert result.halted
    assert "holiday_calendar_gap" in result.reasons
    assert result.orders == []
    assert result.liquid_units == 0


def test_fail_closed_blocks_orders_and_fills():
    stale = _good()
    stale.nifty_date = date(2026, 10, 16)
    result = paper_step(_fresh(), stale)
    assert result.halted and "nifty_stale" in result.reasons and result.orders == []

    jump = _good()
    jump.liquid_navs = [(date(2026, 10, 19), 10.0), (date(2026, 10, 20), 10.06)]
    pending = MfState(cash=500.0, pending=[{
        "client_order_id": "mf:test",
        "session": "2026-10-19",
        "side": "buy",
        "scheme": LIQUID_SCHEME,
        "status": "pending",
        "fill_after": "2026-10-19",
        "notional": 500.0,
        "simulated": True,
        "broker_confirmed": False,
    }])
    blocked = paper_step(pending, jump)
    assert blocked.halted and "liquid_nav_jump" in blocked.reasons
    assert blocked.cash == 500.0 and blocked.liquid_units == 0
    assert blocked.orders[0]["status"] == "pending"

    exact = _good()
    exact.liquid_navs = [(date(2026, 10, 19), 10.0), (date(2026, 10, 20), 10.05)]
    assert paper_step(_fresh(), exact).halted is False

    killed = _good()
    killed.kill_switch = True
    stopped = paper_step(_fresh(), killed)
    assert stopped.halted and "kill_switch" in stopped.reasons and stopped.orders == []

    rich = _good()
    rich.starting_capital = 500.01
    assert "capital_outside_band" in paper_step(_fresh(), rich).reasons
    assert paper_step(_fresh(), rich).orders == []
    assert check_mf_capital(500) == []
    assert check_mf_capital(1000) == ["capital_outside_band"]

    live = _good()
    live.trading_mode = "live"
    live.live_trading_enabled = True
    assert "live_mode" in paper_step(_fresh(), live).reasons
    assert paper_step(_fresh(), live).liquid_units == 0

    missing = _good()
    missing.nifty_close = None
    missing.nifty_date = None
    missing.fetch_error = "down"
    failed = paper_step(_fresh(), missing)
    assert failed.halted and "fetch_failed" in failed.reasons and "nifty_missing" in failed.reasons


def test_fixture_day_is_idempotent_and_compounds(tmp_path):
    factory = _factory(tmp_path)
    settings = _settings(tmp_path)
    moment = datetime(2026, 10, 20, 16, 10, tzinfo=IST)
    first = run_daily(settings, moment, snapshot=_good(), factory=factory, write_report=False, backup=False)
    assert first["data_label"] == "FIXTURE"
    assert first["session"] == "2026-10-19"
    assert first["signal"] == "liquid"
    assert first["halted"] is False
    assert first["idempotent"] is False
    assert first["cash"] == pytest.approx(0.0)
    duty = 500.0 * STAMP_DUTY_RATE
    units = (500.0 - duty) / 10.02
    assert first["costs"] == pytest.approx(duty)
    assert first["liquid_units"] == pytest.approx(units)
    assert first["index_units"] == 0
    assert len(first["orders"]) == 1
    order = first["orders"][0]
    assert order["scheme"] == LIQUID_SCHEME
    assert order["status"] == "filled"
    assert order["nav_date"] == "2026-10-20"
    assert order["nav"] == 10.02
    assert order["simulated"] is True
    assert order["broker_confirmed"] is False
    assert first["live_order_sent"] is False

    second = run_daily(settings, moment, snapshot=_good(), factory=factory, write_report=False, backup=False)
    assert second["idempotent"] is True
    assert second["id"] == first["id"]
    assert second["liquid_units"] == pytest.approx(units)

    with factory() as db:
        rows = db.scalars(select_decisions()).all()
        assert [row.session_date for row in rows] == [date(2026, 10, 19)]
        audits = db.scalars(select_audits()).all()
        assert len(audits) >= 2

    later = _good()
    later.nifty_date = date(2026, 10, 21)
    later.nifty_close = 20100.0
    later.dma200 = 21100.0
    later.liquid_navs = list(_good().liquid_navs) + [(date(2026, 10, 21), 10.03)]
    later.index_navs = list(_good().index_navs) + [(date(2026, 10, 21), 102.0)]
    compound = run_daily(
        settings,
        datetime(2026, 10, 21, 16, 10, tzinfo=IST),
        snapshot=later,
        factory=factory,
        write_report=False,
        backup=False,
    )
    assert compound["session"] == "2026-10-21"
    assert compound["orders"] == []
    assert compound["liquid_units"] == pytest.approx(units)
    assert compound["equity"] == pytest.approx(units * 10.03)
    assert compound["halted"] is False


def test_pending_buy_fills_once_when_nav_arrives(tmp_path):
    factory = _factory(tmp_path)
    settings = _settings(tmp_path)
    moment = datetime(2026, 10, 20, 16, 10, tzinfo=IST)
    waiting = _good()
    waiting.asof = date(2026, 10, 19)
    waiting.liquid_navs = [(date(2026, 10, 16), 10.0), (date(2026, 10, 19), 10.01)]
    waiting.index_navs = [(date(2026, 10, 16), 100.0), (date(2026, 10, 19), 101.0)]
    first = run_daily(settings, moment, snapshot=waiting, factory=factory, write_report=False, backup=False)
    assert first["liquid_units"] == 0
    assert first["cash"] == 500
    assert first["equity"] == 500
    assert first["orders"][0]["status"] == "pending"
    filled = run_daily(settings, moment, snapshot=_good(), factory=factory, write_report=False, backup=False)
    assert filled["id"] == first["id"]
    assert filled["orders"][0]["status"] == "filled"
    assert len(filled["orders"]) == 1
    assert filled["liquid_units"] == pytest.approx((500.0 - 500.0 * STAMP_DUTY_RATE) / 10.02)


def test_switch_sells_then_buys_the_other_fund():
    state = MfState(cash=0.0, liquid_units=10.0)
    market = _good()
    market.nifty_close = 25000.0
    market.dma200 = 24000.0
    market.index_navs = [(date(2026, 10, 16), 100.0), (date(2026, 10, 19), 101.0), (date(2026, 10, 21), 102.0)]
    market.asof = date(2026, 10, 21)
    result = paper_step(state, market)
    assert result.halted is False
    assert result.signal == "index"
    assert result.liquid_units == 0
    assert result.cash == pytest.approx(0.0)
    proceeds = 10.0 * 10.02
    duty = proceeds * STAMP_DUTY_RATE
    assert result.index_units == pytest.approx((proceeds - duty) / 102.0)
    assert [order["side"] for order in result.orders] == ["sell", "buy"]
    assert result.orders[0]["nav_date"] == "2026-10-20"
    assert result.orders[1]["scheme"] == INDEX_SCHEME
    assert result.orders[1]["nav_date"] == "2026-10-21"


def test_retries_then_fetches(monkeypatch):
    calls = {"n": 0}

    def flaky(session, asof, cache):
        calls["n"] += 1
        if calls["n"] < 3:
            raise FetchError("temporary")
        return _good()

    monkeypatch.setattr("setu.jobs.mf_paper._load_once", flaky)
    loaded = load_market(date(2026, 10, 19), date(2026, 10, 20), retries=(0, 0, 0), sleep=lambda _delay: None)
    assert calls["n"] == 3
    assert loaded.data_label == "FIXTURE"


def test_sqlite_backup_copies_the_file(tmp_path):
    source = tmp_path / "book.db"
    engine = make_engine(f"sqlite:///{source}")
    init_db(engine)
    factory = session_factory(engine)
    with factory() as db:
        db.add(SystemHealth(component="mf_paper", status="ok", detail="test"))
        db.commit()
    result = backup_database(f"sqlite:///{source}", tmp_path / "backups")
    assert result["status"] == "ok"
    assert result["kind"] == "sqlite_copy"
    copied = session_factory(make_engine(f"sqlite:///{result['path']}"))
    with copied() as db:
        row = db.scalar(select_health())
        assert row.status == "ok"


def test_scheduler_runs_the_mf_job_once():
    calls = {"n": 0}

    def job():
        calls["n"] += 1

    scheduler = start_scheduler(job)
    try:
        scheduled = scheduler.get_job("mf-paper-session")
        assert scheduled is not None
        assert scheduled.max_instances == 1
        assert scheduled.coalesce is True
        assert scheduled.misfire_grace_time == 6 * 3600
        text = str(scheduled.trigger)
        assert "16" in text and "10" in text and "mon-fri" in text
    finally:
        scheduler.shutdown(wait=False)


def test_health_reports_mf_fields(tmp_path):
    settings = _settings(tmp_path).model_copy(
        update={"dashboard_username": "operator", "dashboard_password": "desk-password"}
    )
    client = TestClient(create_app(settings))
    auth = ("operator", "desk-password")
    payload = client.get("/health", auth=auth).json()
    assert payload["execution"] == "paper_simulated"
    assert payload["mf_strategy"] == "mf_nifty_trend"
    assert payload["mf"] is None
    assert payload["config_issues"] == []
    assert payload["live_trading_enabled"] is False
    page = client.get("/", auth=auth)
    assert "WealthNest direct plan" in page.text
    assert "No session has been recorded" in page.text


def test_stock_gate_stays_closed_and_capital_constructor_is_unchanged():
    assert trials() == 7
    assert "mf_nifty_trend" not in load_enabled_candidates()
    assert Settings(starting_equity=1_000_000).starting_equity == 1_000_000
    assert "capital_outside_band" not in validate_settings(Settings(starting_equity=1_000_000))
    assert validate_settings(Settings(trading_mode="live", live_trading_enabled=True)) == ["not_paper"]


def _fresh() -> MfState:
    return MfState(cash=500.0)


def _good(**overrides) -> MarketView:
    view = MarketView(
        session=date(2026, 10, 19),
        asof=date(2026, 10, 20),
        nifty_close=20000.0,
        nifty_date=date(2026, 10, 19),
        dma200=21000.0,
        index_navs=[(date(2026, 10, 16), 100.0), (date(2026, 10, 19), 101.0)],
        liquid_navs=[(date(2026, 10, 16), 10.0), (date(2026, 10, 19), 10.01), (date(2026, 10, 20), 10.02)],
        starting_capital=500.0,
        calendar_covers=True,
        data_label="FIXTURE",
        nifty_source="FIXTURE",
        nav_source="FIXTURE",
    )
    for key, value in overrides.items():
        setattr(view, key, value)
    return view


def _settings(tmp_path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'mf.db'}",
        trading_mode="paper",
        live_trading_enabled=False,
        starting_equity=500.0,
    )


def _factory(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'mf.db'}")
    init_db(engine)
    return session_factory(engine)


def select_decisions():
    from sqlalchemy import select

    return select(MfDecision).order_by(MfDecision.session_date)


def select_audits():
    from sqlalchemy import select

    return select(AuditLog).where(AuditLog.action == "mf_decision")


def select_health():
    from sqlalchemy import select

    return select(SystemHealth).where(SystemHealth.component == "mf_paper")
