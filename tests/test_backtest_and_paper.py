from datetime import timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from setu.backtest.engine import run_backtest
from setu.config import Settings
from setu.data.calendar import earliest_fill_date
from setu.data.feeds import parse_bse_payload
from setu.data.fixture_book import demo_fixture
from setu.jobs.session import run_paper_session
from setu.monitoring.app import create_app
from setu.quant.adjust import CorporateAction
from setu.strategy.score import WEIGHTS


def test_weights_match_the_spec():
    assert WEIGHTS == {
        "event": 25.0,
        "trend": 25.0,
        "volume": 15.0,
        "credibility": 15.0,
        "financial": 10.0,
        "timing": 10.0,
    }


def test_backtest_does_not_fill_before_the_information_is_known():
    book = demo_fixture()
    result = run_backtest(
        bars=book["bars"],
        benchmark=book["benchmark"],
        events=book["bt_events"],
        meta=book["meta"],
        starting_equity=1_000_000,
    )
    assert result.metrics["trades"] >= 1
    for fill in result.fills:
        if fill["side"] != "BUY":
            continue
        event = next(item for item in book["bt_events"] if item.symbol == fill["symbol"] and item.event_type == fill["event_type"])
        assert fill["date"] >= earliest_fill_date(event.published_at).isoformat()
        assert fill["broker_confirmed"] is False
    order_signals = [row for row in result.signals if row["symbol"] == "FIX_ORDER"]
    assert order_signals
    assert order_signals[0]["feature_date"] < order_signals[0]["date"]


def test_truncated_history_matches_the_full_run_through_the_cutoff():
    book = demo_fixture()
    full = run_backtest(book["bars"], book["benchmark"], book["bt_events"], book["meta"], starting_equity=1_000_000)
    cutoff = book["days"][230]
    trimmed = {
        symbol: frame.loc[frame.index <= cutoff]
        for symbol, frame in book["bars"].items()
    }
    short = run_backtest(
        trimmed,
        book["benchmark"].loc[book["benchmark"].index <= cutoff],
        book["bt_events"],
        book["meta"],
        starting_equity=1_000_000,
    )
    common = full.equity.index.intersection(short.equity.index)
    assert not common.empty
    pd.testing.assert_series_equal(full.equity.loc[common], short.equity.loc[common], check_names=False)


def test_future_split_does_not_change_the_raw_fill():
    book = demo_fixture()
    plain = run_backtest(book["bars"], book["benchmark"], book["bt_events"], book["meta"], starting_equity=1_000_000)
    split_day = book["days"][250]
    with_split = run_backtest(
        book["bars"],
        book["benchmark"],
        book["bt_events"],
        book["meta"],
        actions={"FIX_ORDER": [CorporateAction(split_day, 2, "split", "FIX_ORDER")]},
        starting_equity=1_000_000,
    )
    plain_buys = [row for row in plain.fills if row["side"] == "BUY" and row["symbol"] == "FIX_ORDER"]
    split_buys = [row for row in with_split.fills if row["side"] == "BUY" and row["symbol"] == "FIX_ORDER"]
    assert plain_buys and split_buys
    assert plain_buys[0]["date"] < split_day.isoformat()
    assert plain_buys[0]["price"] == pytest.approx(split_buys[0]["price"])
    assert plain_buys[0]["qty"] == split_buys[0]["qty"]


def test_ai_veto_removes_a_trade_and_cannot_add_one():
    book = demo_fixture()
    base = run_backtest(book["bars"], book["benchmark"], book["bt_events"], book["meta"], starting_equity=1_000_000)
    vetoed = run_backtest(
        book["bars"], book["benchmark"], book["bt_events"], book["meta"], veto_symbols={"FIX_ORDER"}, starting_equity=1_000_000
    )
    assert base.metrics["trades"] > vetoed.metrics["trades"]
    assert not any(trade.symbol == "FIX_ORDER" for trade in vetoed.trades)


def test_paper_session_is_simulated_and_dedupes(tmp_path):
    book = demo_fixture()
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'paper.db'}",
        trading_mode="paper",
        live_trading_enabled=False,
        ai_provider="disabled",
        operator_authorisation="secret",
        starting_equity=1_000_000,
    )
    summary = run_paper_session(
        settings,
        bars=book["bars"],
        benchmark=book["benchmark"],
        events=book["events"],
        meta=book["meta"],
        asof=book["asof"] + timedelta(minutes=1),
        data_label="FIXTURE_NOT_REAL",
        notes=["synthetic"],
        enabled_strategies={"material_order"},
    )
    assert summary["data_label"] == "FIXTURE_NOT_REAL"
    assert summary["broker_confirmed_fills"] == 0
    states = {(row["symbol"], row["strategy_version"], row["state"]) for row in summary["signals"]}
    assert ("FIX_ORDER", "baseline-event-v1", "BUY_CANDIDATE") in states
    assert ("FIX_ORDER", "ai-assisted-v1", "NO_TRADE") in states
    assert ("FIX_QUIET", "baseline-event-v1", "NO_TRADE") in states
    assert ("FIX_STRESS", "baseline-event-v1", "AVOID") in states
    buys = [row for row in summary["orders"] if row["side"] == "BUY" and row["symbol"] == "FIX_ORDER"]
    assert len(buys) == 1
    assert buys[0]["status"] == "FILLED"
    assert buys[0]["broker_confirmed"] is False
    assert summary["costs"] > 0


def test_paper_session_does_not_trade_when_no_strategy_is_enabled(tmp_path):
    book = demo_fixture()
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'cash.db'}",
        trading_mode="paper",
        live_trading_enabled=False,
        ai_provider="disabled",
        operator_authorisation="secret",
        starting_equity=1_000_000,
    )
    summary = run_paper_session(
        settings,
        bars=book["bars"],
        benchmark=book["benchmark"],
        events=book["events"],
        meta=book["meta"],
        asof=book["asof"] + timedelta(minutes=1),
        data_label="FIXTURE_NOT_REAL",
        enabled_strategies=set(),
    )
    assert summary["orders"] == []
    assert summary["enabled_strategies"] == []
    assert any("strategy_not_enabled" in (row.get("reasons") or []) for row in summary["rejections"])


def test_bse_parser_reads_the_table_shape_without_calling_the_site():
    payload = {
        "Table": [
            {
                "NEWSID": "fixture-1",
                "SCRIP_CD": "999999",
                "NEWSSUB": "Fixture Co - Board meeting",
                "HEADLINE": "This fixture is not a BSE filing.",
                "DT_TM": "2026-10-19T18:05:00",
                "ISIN": "INE000000000",
            }
        ]
    }
    rows = parse_bse_payload(payload, "https://api.bseindia.com/fixture")
    assert len(rows) == 1
    assert rows[0].source == "bse"
    assert rows[0].label == "MARKET"
    assert "fixture" in rows[0].body.lower() or "Fixture" in rows[0].title


def test_dashboard_empty_and_kill_switch(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'desk.db'}",
        trading_mode="paper",
        live_trading_enabled=False,
        operator_authorisation="secret",
        dashboard_username="operator",
        dashboard_password="desk-password",
    )
    client = TestClient(create_app(settings))
    auth = ("operator", "desk-password")
    assert client.get("/health").status_code == 401
    health = client.get("/health", auth=auth)
    assert health.status_code == 200
    assert health.json()["execution"] == "paper_simulated"
    page = client.get("/", auth=auth)
    assert page.status_code == 200
    assert "No session has been recorded" in page.text
    scanner = client.get("/scanner", auth=auth)
    assert "No signals yet" in scanner.text
    csrf = client.cookies.get("setu_csrf")
    assert csrf
    stopped = client.post(
        "/kill-switch",
        data={"confirm": "stop", "csrf_token": csrf},
        auth=auth,
        follow_redirects=False,
    )
    assert stopped.status_code == 303
    assert client.get("/health", auth=auth).json()["kill_switch"] is True
    released = client.post(
        "/kill-switch/release",
        data={"token": "secret", "csrf_token": csrf},
        auth=auth,
        follow_redirects=True,
    )
    assert released.status_code == 200
    assert client.get("/health", auth=auth).json()["kill_switch"] is False
