import pytest

from setu.strategy.costs import CostSchedule, intraday_flat_round_trip, intraday_schedule, round_trip_variable_rate, trade_costs


def test_nse_delivery_buy_matches_published_components():
    # ₹1 crore delivery buy. Component rates are the April 2026 cash schedule.
    costs = trade_costs("BUY", 10_000_000, "NSE", CostSchedule())
    assert costs.stt == pytest.approx(10_000)
    assert costs.exchange_txn == pytest.approx(306.99)
    assert costs.sebi == pytest.approx(10)
    assert costs.ipft == pytest.approx(0.01)
    assert costs.stamp == pytest.approx(1_500)
    assert costs.brokerage == 0
    assert costs.dp == 0
    assert costs.gst == pytest.approx(0.18 * (306.99 + 10 + 0.01))


def test_sell_has_no_stamp_and_charges_dp():
    costs = trade_costs("SELL", 10_000_000, "NSE", CostSchedule())
    assert costs.stamp == 0
    assert costs.stt == pytest.approx(10_000)
    assert costs.dp == pytest.approx(15.93)


def test_bse_transaction_charge_differs_from_nse():
    nse = trade_costs("BUY", 10_000_000, "NSE")
    bse = trade_costs("BUY", 10_000_000, "BSE")
    assert bse.exchange_txn == pytest.approx(375)
    assert bse.exchange_txn != pytest.approx(nse.exchange_txn)


def test_brokerage_cap():
    schedule = CostSchedule(brokerage_pct=0.001, brokerage_cap_inr=20)
    assert trade_costs("BUY", 1_000_000, "NSE", schedule).brokerage == pytest.approx(20)
    assert trade_costs("BUY", 1_000, "NSE", schedule).brokerage == pytest.approx(1)


def test_round_trip_is_positive_and_small():
    rate = round_trip_variable_rate("NSE")
    assert 0.002 < rate < 0.004


def test_intraday_square_off_has_no_dp_and_sell_side_stt_only():
    schedule = intraday_schedule()
    buy = trade_costs("BUY", 10_000, "NSE", schedule)
    sell = trade_costs("SELL", 10_000, "NSE", schedule)
    assert buy.dp == 0
    assert sell.dp == 0
    assert buy.stt == 0
    assert sell.stt == pytest.approx(2.5)
    assert buy.stamp == pytest.approx(0.3)
    assert sell.stamp == 0
    assert buy.brokerage == 0
    assert sell.gst == pytest.approx(0.18 * (sell.exchange_txn + sell.sebi + sell.ipft))
    check = intraday_flat_round_trip(500)
    assert check["exceeds_daily_loss_limit"] is False
    assert check["flat_round_trip"] < 5
    assert check["daily_loss_limit"] == 5
