"""Overnight cash sweep for the paper book.

A subscription placed after the cash close is past SEBI's purchase cut-off.
Standard redemption cash is credited on T+1 to the bank, so it is not in the
broker at the next 09:15 open. This module keeps the trading float as a buffer
and does not invent a NAV. A labelled measurement of published AMFI NAVs is
not paper profit.
"""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

from setu.data.calendar import is_trading_day, next_trading_day
from setu.paths import artifact_dir
from setu.strategy.mf_trend import STAMP_DUTY_FROM, STAMP_DUTY_RATE
from setu.timeutil import MARKET_OPEN, as_ist

SCHEME_CODE = 119110
SCHEME_NAME = "HDFC Overnight Fund - Growth Option - Direct Plan"
SCHEME_ISIN = "INF179KB1HT1"
SCHEME_EXIT_LOAD = 0.0
SCHEME_MIN_APPLICATION_INR = 100.0
SCHEME_SSD = "https://portal.amfiindia.com/spages/SSD_869.pdf"
NAV_SOURCE = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx"

LIQUID_SCHEME_CODE = 103734
LIQUID_SCHEME_NAME = "Quantum Liquid Fund - Direct Plan Growth Option"

# SEBI/HO/IMD/DF2/CIR/P/2019/101 dated 20 September 2019, effective the 30th day.
CUTOFF_EFFECTIVE = date(2019, 10, 20)
PURCHASE_CUTOFF = time(13, 30)
PURCHASE_CUTOFF_BEFORE = time(14, 0)
LIQUID_LOAD_FROM = date(2019, 10, 20)
# AMFI minimum graded scale for a liquid fund, cited by AMC addenda to that circular.
LIQUID_EXIT_LOAD = {
    1: 0.000070,
    2: 0.000065,
    3: 0.000060,
    4: 0.000055,
    5: 0.000050,
    6: 0.000045,
}

# SEBI instant-access cap. SBI states the facility on SBI Liquid and SBI Overnight only.
INSTANT_CAP_INR = 50_000.0
INSTANT_FOLIO_FRACTION = 0.90
SBI_INSTANT_MIN_INR = 1_000.0
# HDFC Overnight's scheme summary does not offer instant redemption.
SCHEME_OFFERS_INSTANT = False

# A published overnight move outside this band is a discontinuity, not a day of yield.
MAX_INTERVAL_RATIO = 1.02
MIN_INTERVAL_RATIO = 0.99

CASH_POLICY = "trading buffer keeps the funded cash for the 09:15 open"
VARIANT = "trading_buffer"


def purchase_cutoff(day: date) -> time:
    if day >= CUTOFF_EFFECTIVE:
        return PURCHASE_CUTOFF
    return PURCHASE_CUTOFF_BEFORE


def purchase_nav_rule(received: datetime) -> dict:
    """Before or at the cut-off: previous day's NAV. After it: the next applicable NAV.

    The 2010 circular, as modified, gives an application received after the
    cut-off the closing NAV of the day immediately preceding the next business
    day. A sweep after 15:30 is after both the 14:00 and the 13:30 cut-off.
    """
    local = as_ist(received)
    cutoff = purchase_cutoff(local.date())
    after = local.time() > cutoff
    return {
        "received": local.isoformat(),
        "cutoff": cutoff.strftime("%H:%M"),
        "after_cutoff": after,
        "applicable_nav": (
            "closing NAV of the day immediately preceding the next business day"
            if after
            else "closing NAV of the day immediately preceding the day of receipt"
        ),
        "citation": "SEBI/HO/IMD/DF2/CIR/P/2019/101 dated 20 September 2019, modifying Cir/IMD/DF/19/2010 dated 26 November 2010",
    }


def next_cash_open(moment: datetime) -> date:
    """First NSE cash open at which this clock could send a stock order."""
    local = as_ist(moment)
    day = local.date()
    if is_trading_day(day) and local.time() <= MARKET_OPEN:
        return day
    if is_trading_day(day):
        return next_trading_day(day)
    cursor = day
    while not is_trading_day(cursor):
        cursor += timedelta(days=1)
        if (cursor - day).days > 21:
            raise RuntimeError(f"No cash session within 21 days of {day.isoformat()}")
    return cursor


def redemption_credit_day(request_day: date) -> date:
    """T+1 business-day bank credit. The credit date is not the request morning."""
    return next_trading_day(request_day)


def availability(received: datetime) -> dict:
    """Swept units are not broker cash at the next 09:15."""
    local = as_ist(received)
    open_day = next_cash_open(local)
    credit = redemption_credit_day(open_day)
    return {
        "sweep_clock": local.isoformat(),
        "purchase": purchase_nav_rule(local),
        "next_open": open_day.isoformat(),
        "earliest_redemption_request": open_day.isoformat(),
        "earliest_bank_credit": credit.isoformat(),
        "bank_credit_is_the_next_open": False,
        "works_for_0915": False,
        "payout": "T+1 business day to the registered bank, not the broker ledger at 09:15",
    }


def instant_cap(folio_value: float) -> float:
    if folio_value <= 0:
        return 0.0
    return min(INSTANT_CAP_INR, INSTANT_FOLIO_FRACTION * float(folio_value))


def instant_redemption(folio_value: float, *, amc_offers: bool, minimum_inr: float) -> dict:
    """The SEBI cap is the lower of ₹50,000 and 90% of the folio. Credit is to the bank."""
    cap = instant_cap(folio_value)
    eligible = bool(amc_offers) and cap + 1e-9 >= float(minimum_inr) and cap > 0
    return {
        "cap_inr": round(cap, 4),
        "minimum_inr": float(minimum_inr),
        "amc_offers": bool(amc_offers),
        "eligible_inr": round(cap, 4) if eligible else 0.0,
        "credits_broker_at_0915": False,
        "destination": "registered bank account where an AMC offers the facility",
    }


def liquid_exit_load(allotment: date, holding_days: int) -> float:
    """Graded liquid-fund load. Overnight schemes are not in this scale. Day 7 onward is nil."""
    if allotment < LIQUID_LOAD_FROM:
        return 0.0
    if holding_days >= 7:
        return 0.0
    day = 1 if holding_days <= 1 else holding_days
    return LIQUID_EXIT_LOAD[day]


def plan_account(idle_cash: float, trading_capital: float, received: datetime | None = None) -> dict:
    """Sweep only cash above the trading buffer. The funded book has no such surplus.

    The next session has not promised to need ₹0. Any rupee that is subscribed
    is still out on T+1, so the buffer is the whole trading float.
    """
    idle = float(idle_cash)
    buffer = float(trading_capital)
    surplus = idle - buffer
    swept = surplus if surplus + 1e-9 >= SCHEME_MIN_APPLICATION_INR else 0.0
    if swept < 0:
        swept = 0.0
    clock = availability(received or datetime(2026, 10, 26, 16, 10))
    instant = instant_redemption(idle, amc_offers=SCHEME_OFFERS_INSTANT, minimum_inr=SBI_INSTANT_MIN_INR)
    sbi = instant_redemption(idle, amc_offers=True, minimum_inr=SBI_INSTANT_MIN_INR)
    return {
        "variant": VARIANT,
        "works_for_0915": False,
        "cash_policy": CASH_POLICY,
        "idle_cash_inr": round(idle, 4),
        "trading_buffer_inr": round(buffer, 4),
        "surplus_inr": round(max(surplus, 0.0), 4),
        "swept_inr": round(swept, 4),
        "buffer_stays_in_broker": True,
        "booked_gain_inr": 0.0,
        "booked_gain_per_day_inr": 0.0,
        "live_order": False,
        "scheme_code": SCHEME_CODE,
        "instant_on_this_scheme": instant,
        "sbi_instant_if_that_folio_existed": sbi,
        "availability": clock,
        "why": (
            "A purchase after 15:30 is after the 13:30 cut-off. Redemption cash is credited "
            "on T+1 to the bank, so it is not available at the next 09:15. HDFC Overnight "
            "Direct (119110) does not offer instant redemption in its scheme summary. "
            f"SBI's facility, on SBI Liquid and SBI Overnight, has a ₹{SBI_INSTANT_MIN_INR:.0f} minimum "
            "and pays the bank rather than the broker. At ₹500, 90% of the folio is ₹450, below that minimum. "
            "At ₹25,000 the cap would be ₹22,500 and would still not be broker cash at 09:15. "
            "The buffer is the whole trading float. "
            "Surplus above that float is swept; on this book the surplus is zero when idle cash "
            "equals the trading capital."
        ),
    }


def sweep_report(capital: float, shadow_capital: float, received: datetime | None = None) -> dict:
    """Both notionals keep their own full float. Neither has a surplus to sweep."""
    funded = plan_account(capital, capital, received)
    shadow = plan_account(shadow_capital, shadow_capital, received)
    return {
        "variant": VARIANT,
        "works_for_0915": False,
        "cash_policy": CASH_POLICY,
        "scheme": {
            "code": SCHEME_CODE,
            "name": SCHEME_NAME,
            "isin": SCHEME_ISIN,
            "exit_load": "NIL",
            "exit_load_rate": SCHEME_EXIT_LOAD,
            "minimum_application_inr": SCHEME_MIN_APPLICATION_INR,
            "ssd": SCHEME_SSD,
            "offers_instant_redemption": SCHEME_OFFERS_INSTANT,
        },
        "booked_gain_per_day_inr": {
            str(int(capital)): 0.0,
            str(int(shadow_capital)): 0.0,
        },
        "accounts": {
            str(int(capital)): funded,
            str(int(shadow_capital)): shadow,
        },
        "observed": {
            "label": "NOT_APPLIED",
            "applied_to_paper_pnl": False,
            "status": "not_attached",
        },
        "paper_only": True,
    }


def stamp_rate(allotment: date) -> float:
    if allotment >= STAMP_DUTY_FROM:
        return STAMP_DUTY_RATE
    return 0.0


def interval_result(amount: float, nav0: float, nav1: float, day0: date, day1: date, load_rate: float) -> dict:
    stamp = stamp_rate(day0)
    invested = float(amount)
    duty = invested * stamp
    units = (invested - duty) / float(nav0)
    gross = units * float(nav1)
    load = gross * float(load_rate)
    gain = gross - load - invested
    holding = (day1 - day0).days
    return {
        "from": day0.isoformat(),
        "to": day1.isoformat(),
        "holding_days": holding,
        "nav_from": float(nav0),
        "nav_to": float(nav1),
        "stamp_inr": duty,
        "exit_load_rate": float(load_rate),
        "exit_load_inr": load,
        "gain_inr": gain,
    }


def measure_points(points: list[tuple[date, float]], amount: float, kind: str) -> dict:
    """Net rupees from consecutive published NAVs. Missing dates are not filled in.

    `kind` is `overnight` (exit load nil) or `liquid` (graded load).
    A ratio outside the overnight band is excluded and reported.
    """
    clean = [(day, nav) for day, nav in sorted(points) if nav is not None and float(nav) > 0]
    dedup: dict[date, float] = {}
    for day, nav in clean:
        dedup[day] = float(nav)
    ordered = sorted(dedup.items())
    if len(ordered) < 2:
        return {
            "status": "blocked",
            "reason": "no_published_nav",
            "intervals": 0,
            "calendar_days": 0,
            "excluded": [],
            "gain_inr": None,
            "gain_per_day_inr": None,
            "gain_per_interval_inr": None,
            "applied_to_paper_pnl": False,
        }
    excluded = []
    kept = []
    for (day0, nav0), (day1, nav1) in zip(ordered, ordered[1:]):
        ratio = nav1 / nav0
        if ratio > MAX_INTERVAL_RATIO or ratio < MIN_INTERVAL_RATIO:
            excluded.append({"from": day0.isoformat(), "to": day1.isoformat(), "ratio": ratio})
            continue
        holding = (day1 - day0).days
        if holding <= 0:
            excluded.append({"from": day0.isoformat(), "to": day1.isoformat(), "ratio": ratio, "reason": "non_positive_gap"})
            continue
        load = 0.0 if kind == "overnight" else liquid_exit_load(day0, holding)
        kept.append(interval_result(amount, nav0, nav1, day0, day1, load))
    if not kept:
        return {
            "status": "blocked",
            "reason": "no_usable_interval",
            "intervals": 0,
            "calendar_days": 0,
            "excluded": excluded,
            "gain_inr": None,
            "gain_per_day_inr": None,
            "gain_per_interval_inr": None,
            "applied_to_paper_pnl": False,
        }
    total = sum(row["gain_inr"] for row in kept)
    days = sum(row["holding_days"] for row in kept)
    return {
        "status": "measured",
        "intervals": len(kept),
        "calendar_days": days,
        "excluded": excluded,
        "first": kept[0]["from"],
        "last": kept[-1]["to"],
        "gain_inr": total,
        "gain_per_day_inr": total / days,
        "gain_per_interval_inr": total / len(kept),
        "stamp_inr": sum(row["stamp_inr"] for row in kept),
        "exit_load_inr": sum(row["exit_load_inr"] for row in kept),
        "applied_to_paper_pnl": False,
        "last_interval": kept[-1],
    }


def latest_completed(points: list[tuple[date, float]], session: date, amount: float, kind: str) -> dict:
    """The last published gap that ends on or before `session`. No NAV is created for a missing day."""
    eligible = [(day, nav) for day, nav in points if day <= session and nav is not None and float(nav) > 0]
    measured = measure_points(eligible, amount, kind)
    if measured["status"] != "measured":
        return measured
    last = measured["last_interval"]
    return {
        "status": "measured",
        "from": last["from"],
        "to": last["to"],
        "holding_days": last["holding_days"],
        "nav_from": last["nav_from"],
        "nav_to": last["nav_to"],
        "gain_inr": last["gain_inr"],
        "gain_per_day_inr": last["gain_inr"] / last["holding_days"],
        "stamp_inr": last["stamp_inr"],
        "exit_load_inr": last["exit_load_inr"],
        "applied_to_paper_pnl": False,
    }


def parse_amfi_day(text: str) -> date | None:
    cleaned = str(text).strip()
    for pattern in ("%d-%b-%Y", "%d-%B-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, pattern).date()
        except ValueError:
            continue
    return None


def points_from_rows(rows: list[dict]) -> list[tuple[date, float]]:
    points = []
    for row in rows:
        day = row.get("day")
        if not isinstance(day, date):
            day = parse_amfi_day(str(day))
        if day is None:
            continue
        try:
            nav = float(row["nav"])
        except (TypeError, ValueError):
            continue
        if nav <= 0:
            continue
        points.append((day, nav))
    return points


def _round_money(value: float | None) -> float | None:
    if value is None:
        return None
    return round(float(value), 6)


def _summarise(measured: dict) -> dict:
    return {
        "status": measured["status"],
        "intervals": measured.get("intervals"),
        "calendar_days": measured.get("calendar_days"),
        "excluded": len(measured.get("excluded") or []),
        "excluded_intervals": [
            {"from": row.get("from"), "to": row.get("to"), "ratio": None if row.get("ratio") is None else round(float(row["ratio"]), 6)}
            for row in (measured.get("excluded") or [])
        ],
        "first": measured.get("first"),
        "last": measured.get("last"),
        "gain_inr": _round_money(measured.get("gain_inr")),
        "gain_per_day_inr": _round_money(measured.get("gain_per_day_inr")),
        "gain_per_interval_inr": _round_money(measured.get("gain_per_interval_inr")),
        "stamp_inr": _round_money(measured.get("stamp_inr")),
        "exit_load_inr": _round_money(measured.get("exit_load_inr")),
        "applied_to_paper_pnl": False,
    }


def build_observed(
    overnight: list[tuple[date, float]],
    liquid: list[tuple[date, float]],
    *,
    window_start: date,
    window_end: date,
    session: date | None,
    amounts: tuple[float, float] = (500.0, 25_000.0),
    source: str = NAV_SOURCE,
) -> dict:
    """Labelled accrual. `applied_to_paper_pnl` stays false. Booked gain stays zero."""
    window_over = [(day, nav) for day, nav in overnight if window_start <= day <= window_end]
    window_liq = [(day, nav) for day, nav in liquid if window_start <= day <= window_end]
    backtest = {}
    liquid_backtest = {}
    for amount in amounts:
        key = str(int(amount))
        backtest[key] = _summarise(measure_points(window_over, amount, "overnight"))
        liquid_backtest[key] = _summarise(measure_points(window_liq, amount, "liquid"))
    daily = {}
    if session is not None:
        for amount in amounts:
            key = str(int(amount))
            row = latest_completed(overnight, session, amount, "overnight")
            daily[key] = {
                "status": row["status"],
                "from": row.get("from"),
                "to": row.get("to"),
                "holding_days": row.get("holding_days"),
                "nav_from": row.get("nav_from"),
                "nav_to": row.get("nav_to"),
                "gain_inr": _round_money(row.get("gain_inr")),
                "gain_per_day_inr": _round_money(row.get("gain_per_day_inr")),
                "applied_to_paper_pnl": False,
            }
    over_day = backtest[str(int(amounts[0]))].get("gain_per_day_inr")
    liq_day = liquid_backtest[str(int(amounts[0]))].get("gain_per_day_inr")
    return {
        "publication_gaps": _publication_gaps(window_over),
        "label": "NOT_APPLIED",
        "applied_to_paper_pnl": False,
        "status": "measured" if backtest[str(int(amounts[0]))]["status"] == "measured" else "blocked",
        "reason": (
            "This is the published NAV accrual after stamp duty and the scheme exit load. "
            "It is not booked. The swept cash would not be back in the broker at 09:15."
        ),
        "source": source,
        "scheme": {
            "code": SCHEME_CODE,
            "name": SCHEME_NAME,
            "isin": SCHEME_ISIN,
            "exit_load": "NIL",
            "ssd": SCHEME_SSD,
        },
        "window": [window_start.isoformat(), window_end.isoformat()],
        "backtest_per_day_inr": {key: row.get("gain_per_day_inr") for key, row in backtest.items()},
        "backtest": backtest,
        "daily_paper": daily,
        "liquid_comparison": {
            "scheme": LIQUID_SCHEME_CODE,
            "name": LIQUID_SCHEME_NAME,
            "exit_load": "0.0070% on a 1-calendar-day hold for allotments on or after 2019-10-20, then 0.0005 percentage points less each day through day 6, and nil from day 7",
            "chosen": False,
            "backtest_per_day_inr": {key: row.get("gain_per_day_inr") for key, row in liquid_backtest.items()},
            "backtest": liquid_backtest,
            "why_not": (
                "The same cut-off and T+1 payout apply. The graded exit load is charged on a liquid fund. "
                "HDFC Overnight Direct states exit load NIL, so the overnight scheme is the cleaner park for a one-day hold."
            ),
        },
        "overnight_beats_liquid_per_day": (
            over_day is not None and liq_day is not None and over_day >= liq_day
        ),
        "hurdles_applied": False,
        "gate_files_written": False,
        "paper_enabled": False,
    }


def _dedup_nav_rows(rows: list[dict]) -> list[dict]:
    by_day: dict[date, str] = {}
    for row in rows:
        day = row.get("day")
        if not isinstance(day, date):
            day = parse_amfi_day(str(day))
        if day is None:
            continue
        text = str(row.get("nav", "")).strip()
        try:
            if float(text) <= 0:
                continue
        except ValueError:
            continue
        by_day[day] = text
    return [{"day": day.isoformat(), "nav": by_day[day]} for day in sorted(by_day)]


def _publication_gaps(points: list[tuple[date, float]]) -> dict:
    days = sorted({day for day, nav in points})
    if len(days) < 2:
        return {"published_days": len(days), "gaps_longer_than_one_calendar_day": 0, "longest_gap_days": None}
    gaps = [(day1 - day0).days for day0, day1 in zip(days, days[1:])]
    longer = [gap for gap in gaps if gap > 1]
    return {
        "published_days": len(days),
        "gaps_longer_than_one_calendar_day": len(longer),
        "longest_gap_days": max(gaps),
    }


def write_measurement_file(
    overnight_rows: list[dict],
    liquid_rows: list[dict],
    *,
    window_start: date,
    window_end: date,
    session: date,
    source: str,
    retrieved_at: str,
    root: Path | None = None,
) -> dict:
    """Write the labelled measurement. The booked gain stays zero."""
    overnight = points_from_rows(overnight_rows)
    liquid = points_from_rows(liquid_rows)
    observed = build_observed(
        overnight,
        liquid,
        window_start=window_start,
        window_end=window_end,
        session=session,
        source=source,
    )
    payload = {
        "variant": VARIANT,
        "works_for_0915": False,
        "booked_gain_per_day_inr": {"500": 0.0, "25000": 0.0},
        "cash_policy": CASH_POLICY,
        "retrieved_at": retrieved_at,
        "source": source,
        "observed": observed,
        "navs": {
            str(SCHEME_CODE): _dedup_nav_rows(overnight_rows),
            str(LIQUID_SCHEME_CODE): _dedup_nav_rows(liquid_rows),
        },
    }
    path = measurement_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (path.parent / "cash_sweep.md").write_text(render_measurement_md(payload), encoding="utf-8")
    return payload


def render_measurement_md(payload: dict) -> str:
    observed = payload["observed"]
    lines = [
        "# Overnight cash sweep",
        "",
        "Paper only. No live order was sent. No NAV in this note was typed in by hand.",
        "",
        f"Variant: `{payload['variant']}`. The sweep works for 09:15 availability: {payload['works_for_0915']}.",
        "",
        "Booked net gain, after loads, the figure that enters the paper result:",
        "",
        f"- ₹500: ₹{payload['booked_gain_per_day_inr']['500']:.2f} per day",
        f"- ₹25,000: ₹{payload['booked_gain_per_day_inr']['25000']:.2f} per day",
        "",
        payload["cash_policy"] + ".",
        "",
        "Why this variant: a subscription after the 15:30 close is after SEBI's 13:30 purchase cut-off for liquid and overnight funds (SEBI/HO/IMD/DF2/CIR/P/2019/101 dated 20 September 2019, modifying Cir/IMD/DF/19/2010). The applicable purchase NAV is the closing NAV of the day immediately preceding the next business day. Redemption proceeds are credited on T+1 to the bank, so they are not in the broker at the next 09:15. Instant redemption is capped at the lower of ₹50,000 and 90% of the folio, and HDFC Overnight Direct's scheme summary does not offer it. SBI offers it on SBI Liquid and SBI Overnight only, with a ₹1,000 minimum, and the credit is IMPS to the bank. At ₹500 the SBI minimum is not met, because 90% of the folio is ₹450. At ₹25,000 the same facility would allow ₹22,500, and that credit would still land in the bank rather than the broker at 09:15. This book does not open an SBI folio. The buffer is the whole trading float. Surplus above the float would be the only sweep, and both the ₹500 book and the ₹25,000 illustration have surplus ₹0.",
        "",
        f"Scheme: {SCHEME_NAME}, AMFI {SCHEME_CODE}, ISIN {SCHEME_ISIN}. Exit load NIL (`{SCHEME_SSD}`, field 22). Minimum application ₹100. Source: {payload['source']}. Retrieved {payload['retrieved_at']}.",
        "",
        f"Observed accrual label: {observed.get('label')}. applied_to_paper_pnl: {observed.get('applied_to_paper_pnl')}. This is not the paper book's profit.",
        "",
    ]
    if observed.get("status") != "measured":
        lines.append("The observed accrual is blocked. No NAV was invented, so no rupee figure is shown for it.")
        return "\n".join(lines) + "\n"
    window = observed.get("window") or ["", ""]
    gaps = observed.get("publication_gaps") or {}
    lines.append(
        f"Backtest window {window[0]} to {window[1]}. Published days {gaps.get('published_days')}. "
        f"Gaps longer than one calendar day: {gaps.get('gaps_longer_than_one_calendar_day')}. "
        f"Longest published gap: {gaps.get('longest_gap_days')} calendar days. "
        "A missing date is not filled. Weekend and holiday accrual is the change between the published NAVs on either side of the gap, or the Saturday and Sunday NAV when AMFI published one."
    )
    lines.append("")
    lines.append("Rupees per calendar day after stamp duty (0.005% on purchases from 1 July 2020, and none before that) and exit load. Overnight exit load is nil. Not booked:")
    lines.append("")
    for key, value in (observed.get("backtest_per_day_inr") or {}).items():
        detail = (observed.get("backtest") or {}).get(key) or {}
        lines.append(
            f"- ₹{key}: ₹{float(value):.6f} per day "
            f"({detail.get('intervals')} intervals, {detail.get('calendar_days')} calendar days, "
            f"total ₹{detail.get('gain_inr')}, stamp ₹{detail.get('stamp_inr')}, exit load ₹{detail.get('exit_load_inr')}, "
            f"excluded discontinuities {detail.get('excluded')})"
        )
        for gap in detail.get("excluded_intervals") or []:
            lines.append(f"  - excluded {gap.get('from')} to {gap.get('to')}, ratio {gap.get('ratio')}")
    liquid = observed.get("liquid_comparison") or {}
    lines.append("")
    lines.append(
        f"{liquid.get('name')} ({liquid.get('scheme')}) over the same window, on the days AMFI published that scheme, with the graded liquid exit load "
        "(0.0070% on a 1-calendar-day hold for allotments from 20 October 2019). Not chosen and not booked:"
    )
    lines.append("")
    for key, value in (liquid.get("backtest_per_day_inr") or {}).items():
        if value is None:
            lines.append(f"- ₹{key}: blocked")
            continue
        lines.append(f"- ₹{key}: ₹{float(value):.6f} per day")
    lines.append("")
    lines.append(liquid.get("why_not") or "")
    daily = observed.get("daily_paper") or {}
    if daily:
        lines.append("")
        lines.append("Daily paper run, latest published gap on or before the session. Not booked:")
        lines.append("")
        for key, row in daily.items():
            if not isinstance(row, dict) or row.get("gain_per_day_inr") is None:
                lines.append(f"- ₹{key}: blocked. No NAV was invented.")
                continue
            lines.append(
                f"- ₹{key}: ₹{float(row['gain_per_day_inr']):.6f} per day "
                f"from {row.get('from')} at {row.get('nav_from')} to {row.get('to')} at {row.get('nav_to')} "
                f"(holding {row.get('holding_days')} calendar day(s), gain ₹{row.get('gain_inr')})"
            )
    lines.append("")
    lines.append("The stock gate was not rescored. hurdles_applied is false. No strategy was enabled.")
    lines.append("")
    return "\n".join(lines)


def measurement_path(root: Path | None = None) -> Path:
    return (root or artifact_dir()) / "cash_sweep.json"


def load_observed(root: Path | None = None) -> dict | None:
    path = measurement_path(root)
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    observed = payload.get("observed")
    if not isinstance(observed, dict):
        return None
    return observed


def attach_sweep(payload: dict, root: Path | None = None, received: datetime | None = None) -> dict:
    """Add the buffer decision. Observed NAVs are copied from the measurement file when it exists."""
    capital = float(payload.get("capital") or 500.0)
    shadow = float(payload.get("shadow_capital") or 25_000.0)
    report = sweep_report(capital, shadow, received)
    observed = load_observed(root)
    if observed:
        report["observed"] = observed
    payload["sweep"] = report
    payload["cash_policy"] = CASH_POLICY
    return payload


def render_sweep(sweep: dict) -> list[str]:
    booked = sweep.get("booked_gain_per_day_inr") or {}
    lines = [
        "## Overnight cash sweep",
        "",
        f"Variant: {sweep.get('variant')}. Works for the 09:15 open: {sweep.get('works_for_0915')}.",
        "Booked net gain, the number that enters the paper result:",
    ]
    for key, value in booked.items():
        lines.append(f"- ₹{key}: ₹{float(value):.2f} per day")
    observed = sweep.get("observed") or {}
    lines.append(
        f"Observed NAV accrual is {observed.get('label') or 'NOT_APPLIED'} and applied_to_paper_pnl is {observed.get('applied_to_paper_pnl')}."
    )
    if observed.get("status") == "measured":
        lines.append("Backtest rupees per calendar day after stamp duty and exit load, not booked:")
        for key, value in (observed.get("backtest_per_day_inr") or {}).items():
            lines.append(f"- ₹{key}: ₹{float(value):.6f} per day on {SCHEME_NAME} ({SCHEME_CODE})")
        liquid = (observed.get("liquid_comparison") or {}).get("backtest_per_day_inr") or {}
        if liquid:
            lines.append(f"Quantum Liquid Direct ({LIQUID_SCHEME_CODE}), same window, graded exit load, also not booked:")
            for key, value in liquid.items():
                if value is None:
                    continue
                lines.append(f"- ₹{key}: ₹{float(value):.6f} per day")
        daily = observed.get("daily_paper") or {}
        if daily:
            lines.append("Latest published gap on or before the paper session, not booked:")
            for key, row in daily.items():
                if not isinstance(row, dict) or row.get("gain_per_day_inr") is None:
                    lines.append(f"- ₹{key}: blocked, no published NAV was invented")
                    continue
                lines.append(
                    f"- ₹{key}: ₹{float(row['gain_per_day_inr']):.6f} per day from {row.get('from')} NAV {row.get('nav_from')} to {row.get('to')} NAV {row.get('nav_to')}"
                )
    else:
        lines.append("No observed accrual is attached. No NAV was invented, and the booked gain stays ₹0.")
    scheme = sweep.get("scheme") or {}
    lines.append(
        f"Scheme {scheme.get('code')} {scheme.get('name')}. Exit load {scheme.get('exit_load')}. "
        "Paper only. No live order."
    )
    lines.append("")
    return lines
