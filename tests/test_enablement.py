"""The gate is closed unless validation evidence clears every pre-registered hurdle."""

from __future__ import annotations

_XBRL = """<?xml version="1.0" encoding="UTF-8"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:in-bse-fin="http://example.test/fin">
  <xbrli:context id="OneOperatingExpenses01D">
    <xbrli:entity><xbrli:identifier scheme="http://example.test">EX</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2020-01-01</xbrli:startDate><xbrli:endDate>2020-03-31</xbrli:endDate></xbrli:period>
    <xbrli:scenario><explicitMember dimension="in-bse-fin:DetailsOfOtherExpensesAxis">in-bse-fin:OneOperatingExpenses01Member</explicitMember></xbrli:scenario>
  </xbrli:context>
  <in-bse-fin:DateOfStartOfReportingPeriod contextRef="OneD">2020-01-01</in-bse-fin:DateOfStartOfReportingPeriod>
  <in-bse-fin:DateOfEndOfReportingPeriod contextRef="OneD">2020-03-31</in-bse-fin:DateOfEndOfReportingPeriod>
  <in-bse-fin:RevenueFromOperations contextRef="OneD" unitRef="INR" decimals="0">1000</in-bse-fin:RevenueFromOperations>
  <in-bse-fin:ProfitLossForPeriod contextRef="OneD" unitRef="INR" decimals="0">100</in-bse-fin:ProfitLossForPeriod>
  <in-bse-fin:RevenueFromOperations contextRef="OneOperatingExpenses01D" unitRef="INR" decimals="0">1</in-bse-fin:RevenueFromOperations>
</xbrli:xbrl>
"""

import json
from datetime import date

import pandas as pd
import pytest

from setu.backtest.book import run_signal_book
from setu.data.xbrl import parse_xbrl
from setu.research.enablement import (
    choose_idle_baseline,
    evaluate_candidate,
    load_enabled_candidates,
)
from setu.strategy.candidates import candidate_ids, trials


def test_primary_statement_context_is_not_a_dimensional_breakdown():
    figures = parse_xbrl(_XBRL, date(2020, 1, 1), date(2020, 3, 31))
    assert figures is not None
    assert figures.revenue == 1000
    assert figures.net_profit == 100


def test_trial_count_matches_the_frozen_candidate_list():
    assert trials() == 7
    assert len(set(candidate_ids())) == 7


def test_gate_rejects_a_series_that_reaches_the_untouched_test():
    equity = pd.Series({date(2021, 12, 31): 100.0, date(2022, 1, 3): 101.0})
    metrics = {"net_return": 0.2, "trades": 40, "profit_factor": 2.0, "avg_trade_pnl": 10.0, "max_drawdown": -0.05}
    with pytest.raises(RuntimeError):
        evaluate_candidate(equity, metrics, [{"net_return": 0.01}] * 4, pd.Series(dtype="float64"), trials())


def test_cash_yield_without_trades_does_not_pass():
    dates = list(pd.bdate_range("2016-01-04", periods=420).date)
    equity = pd.Series([100.0 * (1.0002**i) for i in range(len(dates))], index=dates)
    metrics = {
        "net_return": float(equity.iloc[-1] / equity.iloc[0] - 1),
        "trades": 0,
        "profit_factor": None,
        "avg_trade_pnl": None,
        "max_drawdown": -0.01,
    }
    result = evaluate_candidate(equity, metrics, [{"net_return": 0.01}] * 4, pd.Series(0.0002, index=dates), trials())
    assert result["pass"] is False
    assert "validation_trades_below_30" in result["reasons"]
    assert "validation_expectancy_not_positive" in result["reasons"]


def test_liquid_fund_is_preferred_when_validation_drawdown_is_milder():
    choice = choose_idle_baseline(0.04, -0.01, 0.50, -0.35)
    assert choice["choice"] == "liquid_fund"
    assert choice["selected_from"] == "validation_only"


def test_cash_is_the_fallback_when_neither_baseline_made_money():
    choice = choose_idle_baseline(-0.01, -0.02, -0.20, -0.40)
    assert choice["choice"] == "cash"


def test_missing_gate_file_enables_nothing(tmp_path):
    assert load_enabled_candidates(tmp_path / "strategy_gate.json") == set()


def test_gate_file_ignores_unknown_ids(tmp_path):
    path = tmp_path / "strategy_gate.json"
    path.write_text(json.dumps({"enabled": ["rs_uptrend", "not_a_strategy"]}), encoding="utf-8")
    assert load_enabled_candidates(path) == {"rs_uptrend"}


def test_idle_cash_is_credited_on_the_ex_date():
    days = [date(2020, 1, 2), date(2020, 1, 3), date(2020, 1, 6)]
    frame = pd.DataFrame(
        {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1_000_000.0},
        index=days,
    )
    run = run_signal_book({"AAA": frame}, frame, {}, pd.Series({date(2020, 1, 3): 0.01}), days[0], days[-1], 1_000.0)
    assert run.metrics["trades"] == 0
    assert run.metrics["ending_equity"] == pytest.approx(1_010.0)
