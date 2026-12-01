"""One-command daily paper pilot.

Session 1 starts at ₹500. A later session starts from the previous settled
ending balance. The decision uses only a tape dated before the session.
The official open and close, when the bhavcopy exists, settle the shadow.
Nothing here sends a live order, and nothing here changes the gate.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

from setu.data.bhavcopy import fetch_udiff_cash
from setu.data.calendar import holidays, is_trading_day, previous_trading_day
from setu.jobs.daily_equity import (
    PAPER_CAPITAL,
    SHADOW_CAPITAL,
    load_combination_gate,
    screen_session,
)
from setu.paths import artifact_dir
from setu.research.enablement import MIN_DEFLATED_SHARPE, MIN_PROFIT_FACTOR, MIN_TRADES
from setu.risk.engine import preservation_limits
from setu.strategy.costs import CostSchedule, execution_drag_rate, intraday_flat_round_trip, intraday_schedule, trade_costs
from setu.strategy.variants import round_trip_pnl
from setu.timeutil import MARKET_CLOSE, as_ist, now_ist

LEDGER_NAME = "paper_pilot_ledger.json"
SHADOW_LIMIT = 10


def run_paper_pilot(
    moment: datetime | None = None,
    *,
    prior_rows: list[dict] | None = None,
    today_rows: list[dict] | None = None,
    prior_nse: dict | None = None,
    prior_bse: dict | None = None,
    today_nse: dict | None = None,
    today_bse: dict | None = None,
    root: Path | None = None,
    fetch: bool = True,
) -> dict:
    """Open screen before the close. Settle the official tape after 15:30."""
    moment = as_ist(moment or now_ist())
    day = moment.date()
    root = root or artifact_dir()
    if not is_trading_day(day):
        return _skip(day, moment, root)
    ledger = _load(root)
    opening = _opening_balance(ledger, day)
    existing = _session(ledger, day)
    if moment.time() <= MARKET_CLOSE and today_rows is None:
        if existing and existing.get("phase") == "open" and existing.get("prior_names") and (existing.get("cost_model") or {}).get("name") == intraday_schedule().name:
            return existing
        return _open(
            day,
            moment,
            opening,
            root,
            prior_rows=prior_rows,
            prior_nse=prior_nse,
            prior_bse=prior_bse,
            fetch=fetch,
        )
    if existing and existing.get("phase") == "settled" and not _tape_incomplete(existing):
        if fetch and not existing.get("gainers"):
            existing = _attach_gainers(existing, day, root)
        if fetch and not existing.get("open_signals"):
            return _attach_open_signals(existing, day, root)
        return existing
    if existing and existing.get("phase") in {"open", "awaiting_tape", "settled"} and _tape_incomplete(existing) and moment.time() > MARKET_CLOSE:
        return _settle(existing, day, moment, root, today_rows, today_nse, today_bse, fetch)
    if existing is None or existing.get("phase") != "open":
        existing = _open(
            day,
            moment,
            opening,
            root,
            prior_rows=prior_rows,
            prior_nse=prior_nse,
            prior_bse=prior_bse,
            fetch=fetch,
        )
    return _settle(existing, day, moment, root, today_rows, today_nse, today_bse, fetch)


def latest_pilot(root: Path | None = None) -> dict | None:
    ledger = _load(root or artifact_dir())
    sessions = ledger.get("sessions") or []
    return sessions[-1] if sessions else None


def open_to_close_pnl(raw_open: float, raw_close: float, capital: float, schedule: CostSchedule | None = None) -> dict:
    """Buy the official open and sell the official close. A missing print is not a fill.

    Size is the largest whole-share quantity whose buy outlay fits in cash.
    There is no margin multiplier.
    """
    schedule = schedule or intraday_schedule()
    if raw_open is None or raw_close is None or raw_open <= 0 or raw_close <= 0:
        return {"outcome": "NO_PRINT", "quantity": 0, "pnl": None, "costs": None}
    buy_px = float(raw_open) * (1.0 + execution_drag_rate(schedule))
    qty = int(capital // buy_px) if buy_px > 0 else 0
    while qty >= 1:
        outlay = buy_px * qty + trade_costs("BUY", buy_px * qty, "NSE", schedule).total
        if outlay <= capital:
            break
        qty -= 1
    if qty < 1:
        return {"outcome": "UNAFFORDABLE", "quantity": 0, "pnl": None, "costs": None}
    result = round_trip_pnl(float(raw_open), float(raw_close), qty, schedule)
    return {
        "outcome": "OPEN_TO_CLOSE",
        "quantity": qty,
        "pnl": round(result["pnl"], 4),
        "costs": round(result["costs"], 4),
        "entry": round(result["buy_px"], 4),
        "exit": round(result["sell_px"], 4),
    }


def _open(day, moment, opening, root, *, prior_rows, prior_nse, prior_bse, fetch: bool) -> dict:
    prior = previous_trading_day(day)
    rows, nse_status, bse_status, gaps = _prior_tape(prior, prior_rows, prior_nse, prior_bse, fetch)
    dated = [row for row in rows if row.get("session") == prior.isoformat()]
    if rows and not dated:
        gaps.append("prior_tape_had_no_rows_dated_before_this_session")
    schedule = intraday_schedule()
    screened = screen_session(
        dated,
        gate=load_combination_gate(),
        capital=opening,
        schedule=schedule,
        nse_status=nse_status,
        bse_status=bse_status,
        session=prior.isoformat(),
    )
    from setu.jobs.gainer_study import load_gainer_shadow
    from setu.jobs.premove_study import load_premove_shadow

    gainer = load_gainer_shadow()
    premove = load_premove_shadow()
    agreement = _agreement(screened, gainer, premove)
    reasons = list(screened["book_reasons"])
    if not agreement["several_agree"]:
        reasons.append("independent_signals_do_not_agree")
    cost_model = intraday_flat_round_trip(opening, preservation_limits().max_daily_loss_pct)
    if cost_model["exceeds_daily_loss_limit"]:
        reasons.append("intraday_round_trip_exceeds_daily_loss_limit")
    decision = "NO_TRADE"
    orders: list[dict] = []
    if screened["decision"] == "TRADE" and agreement["several_agree"]:
        decision = "TRADE"
        orders = list(screened["orders"])
    else:
        orders = []
    pnl = 0.0 if decision == "NO_TRADE" else None
    ending = round(opening + pnl, 4) if pnl is not None else None
    record = {
        "session": day.isoformat(),
        "phase": "open",
        "nse_trading_day": True,
        "holiday": None,
        "decided_at": moment.isoformat(),
        "decision": decision,
        "orders": orders,
        "live_order_sent": False,
        "simulated": True,
        "opening_balance": opening,
        "pnl": pnl,
        "ending_balance": ending,
        "balance_note": "No position is open, so the cash balance does not wait for the close." if decision == "NO_TRADE" else "The fill waits for the official open and close.",
        "reasons": reasons,
        "agreement": agreement,
        "prior_session": prior.isoformat(),
        "prior_names": len(dated),
        "nse": screened["nse"],
        "bse": screened["bse"],
        "data_gaps": gaps,
        "setups": _setups(screened, gainer, premove),
        "shadow_status": "pending_official_close",
        "shadow_by_turnover": [],
        "shadow_affordable_at_500": [],
        "shadow_note": "The official open and close are not both known until the bhavcopy. Yesterday's tape was used only for the decision.",
        "intraday": "unavailable",
        "entry_rule": "official open, same session, exit at the official close",
        "gate_unchanged": {"min_trades": MIN_TRADES, "min_profit_factor": MIN_PROFIT_FACTOR, "min_deflated_sharpe": MIN_DEFLATED_SHARPE},
        "daily_loss_limit_inr": opening * preservation_limits().max_daily_loss_pct,
        "cost_model": cost_model,
        "review": _review_open(day, prior, decision, reasons, gaps, agreement, len(dated), _setups(screened, gainer, premove), cost_model),
    }
    _store(root, record)
    _write_report(root, record)
    return record


def _settle(existing, day, moment, root, today_rows, today_nse, today_bse, fetch: bool) -> dict:
    rows, nse_status, bse_status, gaps = _today_tape(day, today_rows, today_nse, today_bse, fetch)
    dated = [row for row in rows if row.get("session") in {None, day.isoformat()}]
    schedule = intraday_schedule()
    fills = []
    pnl = 0.0
    if existing["decision"] == "TRADE":
        by_key = {(row["exchange"], row["symbol"]): row for row in dated}
        for order in existing["orders"]:
            tape = by_key.get((order["exchange"], order["symbol"]))
            if tape is None:
                fills.append({**order, "outcome": "NO_PRINT", "pnl": None})
                continue
            result = open_to_close_pnl(tape.get("open"), tape.get("close"), existing["opening_balance"], schedule)
            fills.append({**order, **result, "official_open": tape.get("open"), "official_close": tape.get("close")})
            if result["pnl"] is not None:
                pnl += result["pnl"]
        pnl = round(pnl, 4)
    ending = round(float(existing["opening_balance"]) + pnl, 4)
    shadow_turnover, shadow_affordable = _shadows(dated, schedule)
    if not dated and existing.get("shadow_by_turnover"):
        shadow_turnover = existing["shadow_by_turnover"]
        shadow_affordable = existing.get("shadow_affordable_at_500") or []
    nse_missing = _exchange_missing(nse_status)
    bse_missing = _exchange_missing(bse_status)
    kept_gaps = [gap for gap in (existing.get("data_gaps") or []) if gap not in {"nse_close_bhavcopy_unreadable", "bse_close_bhavcopy_unreadable"}]
    if nse_missing:
        gaps.append("nse_close_bhavcopy_unreadable")
    if bse_missing:
        gaps.append("bse_close_bhavcopy_unreadable")
    merged_gaps = list(dict.fromkeys([*kept_gaps, *gaps]))
    incomplete = nse_missing or bse_missing
    if incomplete and (dated or shadow_turnover):
        shadow_status = "partial_tape"
    elif dated:
        shadow_status = "official_open_to_close"
    else:
        shadow_status = "official_tape_missing"
    record = {
        **existing,
        "phase": "awaiting_tape" if incomplete else "settled",
        "settled_at": None if incomplete else moment.isoformat(),
        "pnl": pnl,
        "ending_balance": ending,
        "fills": fills,
        "live_order_sent": False,
        "today_names": len(dated),
        "today_nse": _public(nse_status),
        "today_bse": _public(bse_status),
        "data_gaps": merged_gaps,
        "shadow_status": shadow_status,
        "shadow_by_turnover": shadow_turnover,
        "shadow_affordable_at_500": shadow_affordable,
        "shadow_note": (
            "Part of the official tape is missing, so this shadow is only the exchange that published a file. It is not an order, and a missing exchange was not filled in."
            if incomplete
            else "Shadow buys the official open and sells the official close. It is not an order."
        ),
    }
    record["review"] = _review_settled(record)
    if fetch and not incomplete:
        record = _attach_dip_and_sectors(record, day, dated, root)
    _store(root, record)
    _write_report(root, record)
    return record


def _skip(day: date, moment: datetime, root: Path) -> dict:
    name = holidays().get(day)
    reason = name or "weekend"
    ledger = _load(root)
    opening = _opening_balance(ledger, day)
    record = {
        "session": day.isoformat(),
        "phase": "skipped",
        "nse_trading_day": False,
        "holiday": name,
        "decided_at": moment.isoformat(),
        "decision": "SKIPPED",
        "orders": [],
        "live_order_sent": False,
        "opening_balance": opening,
        "pnl": 0.0,
        "ending_balance": opening,
        "reasons": [f"nse_cash_closed:{reason}"],
        "shadow_status": "not_a_session",
        "shadow_by_turnover": [],
        "shadow_affordable_at_500": [],
        "review": f"{day.isoformat()} is not an NSE cash session ({reason}). No screen was run and the paper balance stays {opening:.2f}.",
    }
    _store(root, record)
    _write_report(root, record)
    return record


def _attach_open_signals(record: dict, day: date, root: Path) -> dict:
    """Record the opening-print illustration. It does not change the decision or the balance."""
    from setu.data.bhavcopy import fetch_udiff_cash
    from setu.jobs.open_signal_study import run_open_signal_study
    from setu.strategy.open_signals import illustrate_session

    rows = []
    for exchange in ("NSE", "BSE"):
        rows.extend(fetch_udiff_cash(day, exchange)["rows"])
    picture = illustrate_session(rows)
    picture["session"] = day.isoformat()
    run_open_signal_study(picture)
    record = {
        **record,
        "open_signals": picture,
        "orders": list(record.get("orders") or []),
        "decision": record["decision"],
        "pnl": record.get("pnl"),
        "ending_balance": record.get("ending_balance"),
        "live_order_sent": False,
    }
    _store(root, record)
    _write_report(root, record)
    return record


def _attach_gainers(record: dict, day: date, root: Path) -> dict:
    """Add the settled gainer list. This does not change the decision or the balance."""
    from setu.data.bhavcopy import fetch_udiff_cash
    from setu.data.calendar import previous_trading_day
    from setu.jobs.gainer_study import load_gainer_shadow
    from setu.strategy.gainer_forensics import build_daily_gainers

    prior = previous_trading_day(day)
    today_rows = []
    prior_rows = []
    for exchange in ("NSE", "BSE"):
        today_rows.extend(fetch_udiff_cash(day, exchange)["rows"])
        prior_rows.extend(fetch_udiff_cash(prior, exchange)["rows"])
    shadow = load_gainer_shadow(root)
    record = {
        **record,
        "gainers": build_daily_gainers(
            today_rows,
            prior_rows,
            session=day.isoformat(),
            prior_session=prior.isoformat(),
            enabled_rules=shadow.get("enabled") or [],
        ),
        "orders": list(record.get("orders") or []),
        "decision": record["decision"],
        "pnl": record.get("pnl"),
        "ending_balance": record.get("ending_balance"),
        "live_order_sent": False,
    }
    _store(root, record)
    _write_report(root, record)
    return record


def _agreement(screened: dict, gainer: dict | None = None, premove: dict | None = None) -> dict:
    families = []
    gate = screened.get("gate") or {}
    if gate.get("stock_gate_enabled"):
        families.append("stock_gate")
    if gate.get("cleared"):
        families.append("confluence")
    if (screened.get("downside") or {}).get("enabled"):
        families.append("downside")
    if (screened.get("variants") or {}).get("enabled"):
        families.append("variants")
    if (screened.get("uplift") or {}).get("enabled"):
        families.append("uplift")
    if (screened.get("events") or {}).get("enabled_categories"):
        families.append("events")
    if (gainer or {}).get("enabled"):
        families.append("gainers")
    if (premove or {}).get("enabled"):
        families.append("premove")
    return {
        "families_passed": families,
        "count": len(families),
        "several_agree": len(families) >= 2,
        "defence_not_an_agreement": "Holds that passed at 173 trials failed when the event engine counted 573. They do not count as a signal.",
        "gainer_enabled": list((gainer or {}).get("enabled") or []),
        "premove_enabled": list((premove or {}).get("enabled") or []),
    }


def _setups(screened: dict, gainer: dict | None = None, premove: dict | None = None) -> dict:
    def pack(block, enabled_key="enabled"):
        block = block or {}
        return {"status": block.get("status"), "passed": block.get("passed"), "enabled": block.get(enabled_key) or []}

    return {
        "event_engine": pack(screened.get("events"), "enabled_categories"),
        "uplift": pack(screened.get("uplift")),
        "downside": {"enabled": (screened.get("downside") or {}).get("enabled") or []},
        "variants": pack(screened.get("variants")),
        "defence_auto_trade": (screened.get("defence_review") or {}).get("auto_trade"),
        "event_auto_trade": (screened.get("event_review") or {}).get("auto_trade"),
        "uplift_order": screened.get("uplift_order"),
        "gainers": {"enabled": list((gainer or {}).get("enabled") or []), "passed": (gainer or {}).get("passed")},
        "premove": {"enabled": list((premove or {}).get("enabled") or []), "passed": (premove or {}).get("passed"), "trials": (premove or {}).get("trials")},
        "confirmations": screened.get("confirmations"),
    }


def _shadows(rows: list[dict], schedule: CostSchedule) -> tuple[list[dict], list[dict]]:
    normal = [row for row in rows if row.get("series") in {"EQ", "A", "B", ""}]
    ranked = sorted(normal, key=lambda row: (-(row.get("turnover_inr") or -1.0), row["exchange"], row["symbol"]))
    affordable = [row for row in ranked if row["close"] <= PAPER_CAPITAL]
    return _shadow_rows(ranked[:SHADOW_LIMIT], schedule), _shadow_rows(affordable[:SHADOW_LIMIT], schedule)


def _shadow_rows(rows: list[dict], schedule: CostSchedule) -> list[dict]:
    packed = []
    for rank, row in enumerate(rows, start=1):
        packed.append(
            {
                "rank": rank,
                "symbol": row["symbol"],
                "exchange": row["exchange"],
                "open": row.get("open"),
                "close": row["close"],
                "turnover_inr": row.get("turnover_inr"),
                "simulated_outcome": "SHADOW_NOT_AN_ORDER",
                "capitals": {
                    "500": open_to_close_pnl(row.get("open"), row["close"], PAPER_CAPITAL, schedule),
                    "25000": open_to_close_pnl(row.get("open"), row["close"], SHADOW_CAPITAL, schedule),
                },
            }
        )
    return packed


def _prior_tape(prior: date, rows, nse_status, bse_status, fetch: bool):
    gaps = ["intraday_ticks_not_on_this_machine"]
    if rows is not None:
        return rows, nse_status, bse_status, gaps
    if not fetch:
        gaps.append("prior_tape_not_fetched")
        return [], {"rows": [], "status": None, "error": "not_fetched", "url": None}, {"rows": [], "status": None, "error": "not_fetched", "url": None}, gaps
    nse_status = fetch_udiff_cash(prior, "NSE")
    bse_status = fetch_udiff_cash(prior, "BSE")
    if not nse_status["rows"]:
        gaps.append("nse_prior_bhavcopy_unreadable")
    if not bse_status["rows"]:
        gaps.append("bse_prior_bhavcopy_unreadable")
    return list(nse_status["rows"]) + list(bse_status["rows"]), nse_status, bse_status, gaps


def _today_tape(day: date, rows, nse_status, bse_status, fetch: bool):
    gaps = []
    if rows is not None:
        return rows, nse_status, bse_status, gaps
    if not fetch:
        gaps.append("official_close_not_fetched")
        return [], None, None, gaps
    nse_status = fetch_udiff_cash(day, "NSE")
    bse_status = fetch_udiff_cash(day, "BSE")
    if not nse_status["rows"]:
        gaps.append("nse_close_bhavcopy_unreadable")
    if not bse_status["rows"]:
        gaps.append("bse_close_bhavcopy_unreadable")
    return list(nse_status["rows"]) + list(bse_status["rows"]), nse_status, bse_status, gaps


def _public(status: dict | None) -> dict:
    if not status:
        return {"rows": 0, "status": None, "error": "not_requested", "url": None}
    return {"rows": len(status.get("rows") or []), "status": status.get("status"), "error": status.get("error") or None, "url": status.get("url")}


def _opening_balance(ledger: dict, day: date) -> float:
    settled = [row for row in ledger.get("sessions") or [] if row.get("phase") in {"settled", "skipped"} and row.get("session") < day.isoformat() and row.get("ending_balance") is not None]
    if not settled:
        return PAPER_CAPITAL
    return float(settled[-1]["ending_balance"])


def _review_open(day, prior, decision, reasons, gaps, agreement, names, setups: dict | None = None, cost_model: dict | None = None) -> str:
    setups = setups or {}
    event = (setups.get("event_engine") or {}).get("enabled") or []
    uplift = (setups.get("uplift") or {}).get("enabled") or []
    downside = (setups.get("downside") or {}).get("enabled") or []
    variants = (setups.get("variants") or {}).get("enabled") or []
    gainers = (setups.get("gainers") or {}).get("enabled") or []
    premove = (setups.get("premove") or {}).get("enabled") or []
    return (
        f"{day.isoformat()} is an NSE cash session. The 09:15 decision used the {prior.isoformat()} official tape ({names} dated rows) and no print from {day.isoformat()}. "
        f"Examined the event engine (enabled {event or 'none'}), uplift catalysts (enabled {uplift or 'none'}), "
        f"falling-market setups (enabled {downside or 'none'}), the variant search (enabled {variants or 'none'}), "
        f"gainer pre-move rules (enabled {gainers or 'none'}), "
        f"the pre-move study (enabled {premove or 'none'}), "
        "open-gap and early-volume detectors (enabled none; they are not scored and add no trial), "
        f"and the stored confluence gate. Defence auto-trade is {setups.get('defence_auto_trade')}. "
        f"Passed families: {agreement['count']}. Decision {decision}. No name was picked, so there is no pick to compare with the shadow. "
        f"Reasons: {', '.join(reasons)}. Data gaps: {', '.join(gaps) or 'none'}. "
        "A one-day bhavcopy cannot recompute promoter, delivery, trend, quality, or the 20-session liquidity floor, so those flags stay false. "
        f"{_cost_sentence(cost_model)} "
        "The 1% daily-loss limit was not changed. "
        "The shadow open-to-close result waits for the official bhavcopy after 15:30. No live order was sent."
    )


def _cost_sentence(cost_model: dict | None) -> str:
    if not cost_model:
        return "The cost model was not attached."
    relation = "above" if cost_model["exceeds_daily_loss_limit"] else "inside"
    return (
        f"Intraday square-off on ₹{cost_model['notional']:.0f} costs ₹{cost_model['flat_round_trip']:.2f} "
        f"including spread and slippage, {relation} the ₹{cost_model['daily_loss_limit']:.2f} daily-loss limit. "
        "Brokerage in this schedule is ₹0. There is no DP charge and no leverage."
    )


def _exchange_missing(status: dict | None) -> bool:
    """A fetch that returned no rows is missing. An omitted status is a fixture, not a gap."""
    if not status:
        return False
    return not (status.get("rows") or [])


def _tape_incomplete(record: dict) -> bool:
    gaps = set(record.get("data_gaps") or [])
    return bool(gaps & {"nse_close_bhavcopy_unreadable", "bse_close_bhavcopy_unreadable"}) or record.get("phase") == "awaiting_tape"


def _review_settled(record: dict) -> str:
    if record.get("phase") == "awaiting_tape":
        return (
            f"{record['session']} is past the close. Decision {record['decision']}. "
            f"Paper P&L {record['pnl']}. Ending balance {record['ending_balance']}. "
            f"The shadow has {len(record.get('shadow_by_turnover') or [])} names from the exchange file that arrived. "
            f"Data gaps: {', '.join(record.get('data_gaps') or []) or 'none'}. "
            "A missing bhavcopy was not replaced with a guessed close. The gate hurdles were not changed. No live order was sent."
        )
    return (
        f"Settled {record['session']} from the official cash bhavcopy. Decision {record['decision']}. "
        f"Paper P&L {record['pnl']}. Ending balance {record['ending_balance']}. "
        f"Shadow names {len(record.get('shadow_by_turnover') or [])}. "
        f"Data gaps: {', '.join(record.get('data_gaps') or []) or 'none'}. "
        "The gate hurdles were not changed. No live order was sent."
    )


def _session(ledger: dict, day: date) -> dict | None:
    for row in ledger.get("sessions") or []:
        if row.get("session") == day.isoformat():
            return row
    return None


def _load(root: Path) -> dict:
    path = root / LEDGER_NAME
    if not path.exists():
        return {"sessions": [], "deposit_cap_inr": PAPER_CAPITAL}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"sessions": [], "deposit_cap_inr": PAPER_CAPITAL}


def _store(root: Path, record: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    ledger = _load(root)
    sessions = [row for row in ledger.get("sessions") or [] if row.get("session") != record["session"]]
    sessions.append(record)
    sessions.sort(key=lambda row: row["session"])
    ledger["sessions"] = sessions
    ledger["deposit_cap_inr"] = PAPER_CAPITAL
    ledger["note"] = "Paper only. Session 1 starts at 500. Later sessions start from the previous ending balance. No live order."
    (root / LEDGER_NAME).write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")


def _attach_dip_and_sectors(record: dict, day: date, dated: list[dict], root: Path) -> dict:
    """Paper dip book and official sector indexes. A failure does not invent a fill or change the ₹500 decision."""
    from setu.jobs.dip_track import run_dip_track, sector_moves

    try:
        record["dip_track"] = run_dip_track(day, official_rows=dated, root=root)
    except Exception as exc:
        record["dip_track"] = {
            "status": "error",
            "error": exc.__class__.__name__,
            "gate_passed": False,
            "live_order_sent": False,
            "new_trials": 0,
            "note": "The dip track did not update. No price was invented.",
        }
    try:
        record["sectors"] = sector_moves(day)
    except Exception as exc:
        record["sectors"] = {"status": exc.__class__.__name__, "rows": [], "note": "The index file was not read. No move was invented."}
    return record


def render_dip_lines(record: dict) -> list[str]:
    from setu.jobs.dip_track import render_dip_section

    return render_dip_section(record)


def _write_report(root: Path, record: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Daily paper pilot",
        "",
        f"Session {record['session']}. Phase {record['phase']}. Decision {record['decision']}.",
        "No live order was sent. No leverage, futures, options, or martingale.",
        "",
        record.get("review") or "",
        "",
        f"Opening balance {record.get('opening_balance')}. Paper P&L {record.get('pnl')}. Ending balance {record.get('ending_balance')}.",
        "",
        "## Reasons",
        "",
    ]
    for reason in record.get("reasons") or []:
        lines.append(f"- {reason}")
    gainers = record.get("gainers") or {}
    if gainers:
        lines.extend(["", "## Gainer patterns", "", gainers.get("note") or "", ""])
        lines.append(
            f"Large jumps set aside: {gainers.get('set_aside_large_jumps')}. "
            f"Enabled rules: {', '.join(gainers.get('enabled_rules') or []) or 'none'}. "
            f"Flagged in advance: {len(gainers.get('flagged_in_advance') or [])}."
        )
        shared = gainers.get("shared") or {}
        lines.append(
            f"Among the union of the top lists, prior-day green {_pct(shared.get('prior_green'))}, "
            f"prior-day move of at least 2% {_pct(shared.get('prior_surge'))}, "
            f"prior close at or under ₹100 {_pct(shared.get('price_under_100'))}, "
            f"prior close from ₹100 to ₹500 {_pct(shared.get('price_100_to_500'))}. "
            f"Opened above the previous close {_pct(shared.get('gap_up'))}. That gap is part of the move."
        )
        lines.extend(["", "Top close versus previous close:", ""])
        lines.extend(_gainer_lines(gainers.get("close_to_close") or []))
        lines.extend(["", "Top open to close:", ""])
        lines.extend(_gainer_lines(gainers.get("open_to_close") or []))
        blocked = ", ".join(gainers.get("blocked_today") or []) or "none"
        lines.extend(["", f"Not computed on this two-session tape: {blocked}.", ""])
    opening = record.get("open_signals") or {}
    if opening:
        lines.extend(["", "## Open-time signals", "", opening.get("plain") or "", ""])
        for row in opening.get("names") or []:
            gap = row.get("gap")
            move = row.get("open_to_close")
            lines.append(
                f"- {row['symbol']}: gap {gap if gap is None else f'{float(gap):.2%}'}, "
                f"gap flag {row.get('gap_flag')}, later open-to-close {move if move is None else f'{float(move):.2%}'}. "
                "Fill none. Auto trade False."
            )
        lines.append("")
    lines.extend(render_dip_lines(record))
    lines.extend(["", "## Shadow, highest turnover", ""])
    lines.extend(_shadow_lines(record.get("shadow_by_turnover") or []))
    lines.extend(["", "## Shadow, affordable at ₹500", ""])
    lines.extend(_shadow_lines(record.get("shadow_affordable_at_500") or []))
    lines.append("")
    text = "\n".join(lines)
    (root / f"paper_pilot_{record['session']}.md").write_text(text, encoding="utf-8")
    (root / "paper_pilot_latest.md").write_text(text, encoding="utf-8")


def _pct(value) -> str:
    if value is None:
        return "—"
    return f"{float(value):.1%}"


def _gainer_lines(rows: list[dict]) -> list[str]:
    if not rows:
        return ["No clean gainer cleared the liquidity filter."]
    lines = ["| Symbol | Exchange | Close vs previous | Open to close |", "|---|---|---:|---:|"]
    for row in rows:
        lines.append(
            f"| {row['symbol']} | {row['exchange']} | {float(row['close_vs_prev']):.2%} | {float(row['open_to_close']):.2%} |"
        )
    return lines


def _shadow_lines(rows: list[dict]) -> list[str]:
    if not rows:
        return ["The official open and close are not on file yet."]
    lines = ["| Rank | Symbol | Exchange | Open | Close | ₹500 P&L | ₹25,000 P&L |", "|---|---|---|---:|---:|---:|---:|"]
    for row in rows:
        five = (row.get("capitals") or {}).get("500") or {}
        large = (row.get("capitals") or {}).get("25000") or {}
        lines.append(
            f"| {row['rank']} | {row['symbol']} | {row['exchange']} | {row.get('open')} | {row.get('close')} | {five.get('pnl')} | {large.get('pnl')} |"
        )
    return lines
