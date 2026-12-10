from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from setu.quant.session_regime import NiftySessionSnapshot, classify_nifty_session

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 10, 11, 0, tzinfo=IST)


def snapshot(**changes):
    values = {
        "observed_at": NOW - timedelta(minutes=1),
        "source_timestamp": NOW - timedelta(minutes=1),
        "source_name": "licensed_test_feed",
        "source_status": "ok",
        "nifty_open": 25000.0,
        "nifty_high": 25120.0,
        "nifty_low": 24980.0,
        "nifty_last": 25100.0,
        "nifty_vwap": 25050.0,
        "return_15m_pct": 0.25,
        "advancers": 36,
        "decliners": 12,
        "unchanged": 2,
        "sector_positive_ratio": 0.70,
        "volatility_percentile": 55.0,
    }
    values.update(changes)
    return NiftySessionSnapshot(**values)


def test_bullish_requires_index_momentum_breadth_and_sector_confirmation():
    result = classify_nifty_session(snapshot(), now=NOW)
    assert result.regime == "BULLISH"
    assert result.long_only_posture == "PREFER_RELATIVE_STRENGTH_LONGS"
    assert result.trade_authorized is False


def test_bearish_suppresses_new_longs_and_never_suggests_shorts():
    result = classify_nifty_session(
        snapshot(
            nifty_low=24900.0,
            nifty_last=24950.0,
            nifty_vwap=25020.0,
            return_15m_pct=-0.30,
            advancers=10,
            decliners=38,
            unchanged=2,
            sector_positive_ratio=0.20,
        ),
        now=NOW,
    )
    assert result.regime == "BEARISH"
    assert result.long_only_posture == "NO_NEW_LONGS"
    assert "short_selling_not_permitted" in result.reasons


def test_high_volatility_takes_precedence():
    result = classify_nifty_session(snapshot(volatility_percentile=95), now=NOW)
    assert result.regime == "HIGH_VOLATILITY"
    assert result.long_only_posture == "WAIT_FOR_CONFIRMATION"


def test_mixed_conditions_are_sideways_not_forced_bullish():
    result = classify_nifty_session(
        snapshot(nifty_last=25040, nifty_vwap=25050, return_15m_pct=0.01),
        now=NOW,
    )
    assert result.regime == "SIDEWAYS"
    assert result.long_only_posture == "SELECTIVE_LONGS_ONLY"


def test_missing_or_stale_data_fails_closed():
    missing = classify_nifty_session(None, now=NOW)
    stale = classify_nifty_session(
        snapshot(source_timestamp=NOW - timedelta(minutes=20)),
        now=NOW,
    )
    assert missing.regime == stale.regime == "UNCERTAIN"
    assert missing.long_only_posture == stale.long_only_posture == "NO_TRADE"


def test_unhealthy_feed_fails_closed():
    result = classify_nifty_session(snapshot(source_status="blocked"), now=NOW)
    assert result.status == "UNAVAILABLE"
    assert result.long_only_posture == "NO_TRADE"


def test_future_or_inconsistent_source_timestamps_fail_closed():
    future_observation = classify_nifty_session(
        snapshot(observed_at=NOW + timedelta(minutes=3)),
        now=NOW,
    )
    source_after_observation = classify_nifty_session(
        snapshot(source_timestamp=NOW + timedelta(minutes=2)),
        now=NOW,
    )
    assert future_observation.long_only_posture == "NO_TRADE"
    assert source_after_observation.long_only_posture == "NO_TRADE"


def test_non_integer_breadth_counts_fail_closed():
    result = classify_nifty_session(snapshot(advancers=10.5), now=NOW)
    assert result.status == "UNAVAILABLE"
    assert result.long_only_posture == "NO_TRADE"


def test_invalid_breadth_fails_closed():
    result = classify_nifty_session(
        snapshot(advancers=0, decliners=0, unchanged=0),
        now=NOW,
    )
    assert result.status == "UNAVAILABLE"
    assert "breadth_unavailable" in result.reasons


def test_naive_timestamps_are_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        classify_nifty_session(snapshot(observed_at=datetime(2026, 12, 10, 10, 59)), now=NOW)


def test_outside_cash_session_is_unavailable():
    after_close = datetime(2026, 12, 10, 16, 0, tzinfo=IST)
    result = classify_nifty_session(snapshot(), now=after_close)
    assert result.status == "UNAVAILABLE"
    assert result.long_only_posture == "NO_TRADE"


def test_snapshot_does_not_authorise_execution():
    result = classify_nifty_session(snapshot(), now=NOW).to_dict()
    assert result["trade_authorized"] is False
    assert "orders" not in result
