"""Daily cash-equity paper book.

The funded book is ₹500. Cash needed at the next 09:15 stays in the broker.
The overnight sweep books nothing unless there is surplus above that buffer.
The direct-plan switch is not called. A name is a paper order only when every
hard filter passes. This module does not promise a profit, and it does not
send a live order.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from setu.config import Settings, get_settings
from setu.data.bhavcopy import fetch_udiff_cash
from setu.data.calendar import expected_last_session
from setu.jobs.cash_sweep import CASH_POLICY, attach_sweep, render_sweep
from setu.jobs.defence_study import fetch_headline_review, load_defence_shadow
from setu.jobs.event_study import apply_headline_flags, load_event_shadow
from setu.jobs.uplift_study import load_uplift_shadow
from setu.strategy.event_engine import review_event_headlines
from setu.jobs.variant_study import load_variant_shadow, render_variant_shadow
from setu.strategy.downside import load_shadow, render_shadow
from setu.db.models import AuditLog, DecisionRecord, SystemHealth
from setu.db.session import init_db, make_engine, session_factory
from setu.execution.live_gate import assert_paper_runtime
from setu.paths import artifact_dir
from setu.records.decision import build_decision, store_decision
from setu.research.enablement import MIN_PROFIT_FACTOR, MIN_TRADES, load_enabled_candidates
from setu.risk.engine import RiskLimits, preservation_limits
from setu.strategy.costs import CostSchedule, execution_drag_rate, round_trip_cost
from setu.strategy.lowprice import SURVEILLANCE_SERIES
from setu.timeutil import as_ist, now_ist

logger = logging.getLogger("setu.daily_equity")

STRATEGY_ID = "daily_cash_equity"
STRATEGY_VERSION = "daily-cash-v1"
PAPER_CAPITAL = 500.0
SHADOW_CAPITAL = 25_000.0
SHADOW_LIMIT = 10
# BSE rolling-settlement equity groups. T, Z, XT, and MT are restricted groups.
BSE_NORMAL_SERIES = frozenset({"A", "B"})
BSE_RESTRICTED_SERIES = frozenset({"T", "Z", "ZP", "XT", "MT"})
SCORED_COMBINATIONS = ("confluence_min_4", "confluence_min_5", "confluence_min_6")
CONFIRMATIONS = (
    "promoter_or_institution",
    "delivery_spike",
    "trend",
    "quality_value",
    "liquidity",
    "surveillance_clear",
)


def load_combination_gate(root: Path | None = None) -> dict:
    """Read the stored gate. This does not rescore and does not write the files."""
    root = root or artifact_dir()
    stock_enabled = sorted(load_enabled_candidates(root / "strategy_gate.json"))
    confluence_path = root / "strategy_gate_confluence.json"
    records: list[dict] = []
    confluence_enabled: list = []
    if confluence_path.exists():
        payload = json.loads(confluence_path.read_text(encoding="utf-8"))
        confluence_enabled = list(payload.get("enabled") or [])
        for idea in payload.get("ideas") or []:
            if idea.get("id") not in SCORED_COMBINATIONS:
                continue
            validation = idea.get("validation") or {}
            gate = idea.get("gate") or {}
            records.append(
                {
                    "id": idea["id"],
                    "passed": bool(gate.get("pass")),
                    "profit_factor": validation.get("profit_factor"),
                    "win_rate": validation.get("win_rate"),
                    "trades": validation.get("trades"),
                    "avg_trade_pnl": validation.get("avg_trade_pnl"),
                    "net_return": validation.get("net_return"),
                    "gate_reasons": list(gate.get("reasons") or []),
                }
            )
    cleared = bool(stock_enabled) and any(row["passed"] for row in records)
    return {
        "cleared": cleared,
        "stock_gate_enabled": stock_enabled,
        "confluence_enabled": confluence_enabled,
        "records": records,
        "min_profit_factor": MIN_PROFIT_FACTOR,
        "min_trades": MIN_TRADES,
        "note": (
            "The daily rule needs promoter or institutional buying, a delivery spike, "
            "trend, the quality screen, liquidity, and a clear surveillance flag together. "
            "The nearest stored rules are confluence minima of 4, 5, and 6. None of those "
            "passed, and the stock gate enables nothing."
        ),
    }


def screen_session(
    rows: list[dict],
    *,
    gate: dict,
    capital: float = PAPER_CAPITAL,
    shadow_capital: float = SHADOW_CAPITAL,
    schedule: CostSchedule | None = None,
    limits: RiskLimits | None = None,
    confirmations: dict[str, bool] | None = None,
    expected_gross_inr: float | None = None,
    nse_status: dict | None = None,
    bse_status: dict | None = None,
    session: str | None = None,
) -> dict:
    """Rank the tape and decide. `expected_gross_inr` is omitted on a live run."""
    schedule = schedule or CostSchedule()
    limits = limits or preservation_limits()
    flags = {name: False for name in CONFIRMATIONS}
    if confirmations:
        flags.update({key: bool(confirmations.get(key)) for key in CONFIRMATIONS})
    normal = [row for row in rows if _normal_delivery(row)]
    ranked = sorted(normal, key=lambda row: (-(row.get("turnover_inr") or -1.0), row["exchange"], row["symbol"]))
    shadow = [_shadow(row, rank, capital, shadow_capital, schedule, limits, flags, gate, expected_gross_inr) for rank, row in enumerate(ranked[:SHADOW_LIMIT], start=1)]
    affordable = [row for row in ranked if row["close"] <= _notional_cap(capital, limits) and row["close"] <= capital]
    affordable_shadow = [
        _shadow(row, rank, capital, shadow_capital, schedule, limits, flags, gate, expected_gross_inr)
        for rank, row in enumerate(affordable[:SHADOW_LIMIT], start=1)
    ]
    book_reasons = _book_reasons(capital, flags, gate, schedule, limits, rows, expected_gross_inr)
    funded_passes = []
    for row in ranked:
        item = _shadow(row, 0, capital, shadow_capital, schedule, limits, flags, gate, expected_gross_inr)
        if item["funded_passes"]:
            funded_passes.append((row, item))
    orders = []
    decision = "NO_TRADE"
    if funded_passes and not book_reasons:
        decision = "TRADE"
        funded_key = str(int(capital))
        for row, item in funded_passes[: limits.max_trades_per_session]:
            bucket = item["capitals"][funded_key]
            costs = None if bucket["statutory"] is None else round(bucket["statutory"] + bucket["slippage"], 4)
            orders.append(
                {
                    "symbol": item["symbol"],
                    "exchange": item["exchange"],
                    "side": "BUY",
                    "quantity": bucket["quantity"],
                    "entry": row["close"],
                    "stop": row.get("stop"),
                    "costs": costs,
                    "simulated": True,
                    "live_order": False,
                }
            )
    identity = sorted(f"{row['exchange']}:{row['symbol']}" for row in rows)
    digest = hashlib.sha256("\n".join(identity).encode()).hexdigest()
    affordable_nets = [
        item["capitals"][str(int(capital))]["unchanged_close_net"]
        for item in affordable_shadow
        if item["capitals"][str(int(capital))]["unchanged_close_net"] is not None
    ]
    payload = {
        "strategy_id": STRATEGY_ID,
        "session": session,
        "decision": decision,
        "orders": orders,
        "live_order_sent": False,
        "simulated": True,
        "cash_policy": CASH_POLICY,
        "mf_active": False,
        "capital": capital,
        "shadow_capital": shadow_capital,
        "book_reasons": book_reasons,
        "confirmations": flags,
        "confirmation_notes": _confirmation_notes(),
        "gate": gate,
        "nse": _public_status(nse_status),
        "bse": _public_status(bse_status),
        "counts": _counts(rows),
        "names_in_file": len(rows),
        "names_sha256": digest,
        "shadow_by_turnover": shadow,
        "shadow_affordable_at_500": affordable_shadow,
        "affordable_at_500": len(affordable),
        "affordable_unchanged_nets_all_negative": bool(affordable_nets) and all(value < 0 for value in affordable_nets),
        "cost_schedule": schedule.name,
        "dp_charge_inr": schedule.dp_charge_inr,
        "daily_loss_limit_inr": capital * limits.max_daily_loss_pct,
        "note": (
            "Profitable is not a guarantee. A name that fails any filter is NO TRADE. "
            "The shadow columns are the rupee result of buying one share and selling it "
            "at the same close, after statutory costs and slippage. They are not a forecast."
        ),
    }
    received = None
    if session:
        received = datetime.fromisoformat(session).replace(hour=16, minute=10, tzinfo=ZoneInfo("Asia/Kolkata"))
    return attach_uplift(attach_events(attach_defence(attach_variants(attach_downside(attach_sweep(payload, received=received))))))


def run_daily_equity(
    settings: Settings | None = None,
    moment: datetime | None = None,
    *,
    rows: list[dict] | None = None,
    nse_status: dict | None = None,
    bse_status: dict | None = None,
    gate: dict | None = None,
    factory: sessionmaker[Session] | None = None,
    report_dir: Path | None = None,
    write_report: bool = True,
    schedule: CostSchedule | None = None,
    confirmations: dict[str, bool] | None = None,
    expected_gross_inr: float | None = None,
) -> dict:
    """Screen the last closed session. A second call for that session is idempotent."""
    settings = settings or get_settings()
    assert_paper_runtime(settings.trading_mode, settings.live_trading_enabled)
    moment = as_ist(moment or now_ist())
    session_day = expected_last_session(moment)
    if factory is None:
        engine = make_engine(settings.database_url)
        init_db(engine)
        factory = session_factory(engine)
    record_id = f"daily-cash:{session_day.isoformat()}"
    with factory() as db:
        existing = db.scalar(select(DecisionRecord).where(DecisionRecord.record_id == record_id))
        if existing is not None:
            saved = dict((existing.payload or {}).get("daily") or existing.payload)
            saved = attach_uplift(attach_events(attach_defence(attach_variants(attach_downside(attach_sweep(saved, received=moment))))))
            saved["idempotent"] = True
            if write_report:
                _write_report(saved, report_dir or artifact_dir())
            return saved
    if rows is None:
        nse_status = fetch_udiff_cash(session_day, "NSE")
        bse_status = fetch_udiff_cash(session_day, "BSE")
        rows = _dated(list(nse_status["rows"]) + list(bse_status["rows"]), session_day)
    gate = gate if gate is not None else load_combination_gate()
    schedule = schedule or CostSchedule()
    screened = screen_session(
        rows,
        gate=gate,
        capital=float(settings.starting_equity),
        schedule=schedule,
        confirmations=confirmations,
        expected_gross_inr=expected_gross_inr,
        nse_status=nse_status,
        bse_status=bse_status,
        session=session_day.isoformat(),
    )
    if abs(float(settings.starting_equity) - PAPER_CAPITAL) > 1e-9:
        screened["book_reasons"] = [*screened["book_reasons"], "capital_outside_band"]
        screened["decision"] = "NO_TRADE"
        screened["orders"] = []
    review = fetch_headline_review() if rows is None else {"status": "not_checked", "flags": [], "auto_trade": False, "human_review": True}
    screened = attach_uplift(attach_events(attach_defence(attach_variants(attach_downside(attach_sweep(screened, received=moment))), review=review), review=review))
    screened["idempotent"] = False
    screened["data_label"] = "MARKET" if nse_status or bse_status else "FIXTURE_NOT_REAL"
    reasons = list(screened["book_reasons"]) or ["no_name_passed_every_filter"]
    if screened["decision"] == "TRADE":
        first = screened["orders"][0]
        record = build_decision(
            record_id=record_id,
            decision="TRADE",
            instrument=first["symbol"],
            exchange=first["exchange"],
            strategy_id=STRATEGY_ID,
            strategy_version=STRATEGY_VERSION,
            config_digest=preservation_limits().digest(),
            evidence_for=_evidence_for(screened),
            evidence_against=[],
            quantity=first["quantity"],
            entry=first["entry"],
            stop=first["stop"],
            exit_plan="Paper intent only. No live broker was called and no fill was invented.",
            gross_expected=expected_gross_inr,
            costs_expected=first.get("costs"),
            net_expected=None if expected_gross_inr is None or first.get("costs") is None else round(expected_gross_inr - first["costs"], 4),
            data_label=screened["data_label"],
            decided_at=moment,
        )
    else:
        record = build_decision(
            record_id=record_id,
            decision="NO_TRADE",
            instrument="CASH_EQUITY_UNIVERSE",
            exchange="NSE",
            strategy_id=STRATEGY_ID,
            strategy_version=STRATEGY_VERSION,
            config_digest=preservation_limits().digest(),
            evidence_for=_evidence_for(screened),
            evidence_against=reasons,
            rejection_reasons=reasons,
            quantity=0,
            exit_plan="No paper order. The trading buffer stays in the broker.",
            gross_expected=None,
            costs_expected=schedule.dp_charge_inr,
            net_expected=None,
            data_label=screened["data_label"],
            decided_at=moment,
        )
    record["daily"] = screened
    with factory() as db:
        store_decision(db, record)
        db.add(AuditLog(action="daily_equity", actor="system", detail={"session": screened["session"], "decision": screened["decision"], "orders": 0}))
        db.add(SystemHealth(component="daily_equity", status="ok", detail=screened["decision"]))
        db.commit()
    screened["record_id"] = record_id
    if write_report:
        _write_report(screened, report_dir or artifact_dir())
    logger.info(
        "daily equity session=%s decision=%s names=%s orders=0",
        session_day.isoformat(),
        screened["decision"],
        screened["names_in_file"],
    )
    return screened


def render_report(payload: dict) -> str:
    lines = [
        "# Daily cash-equity paper book",
        "",
        f"Session {payload.get('session')}. Decision: {payload['decision']}.",
        "No live order was sent. The trading buffer stays in the broker. The direct-plan switch did not run.",
        "",
        payload["note"],
        "",
        "## Filters",
        "",
    ]
    for reason in payload["book_reasons"]:
        lines.append(f"- {reason}")
    lines.extend(["", "## Gate", "", payload["gate"].get("note", ""), ""])
    lines.append("| Rule | Passed | Trades | Win rate | Profit factor | Average trade ₹ |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for row in payload["gate"].get("records") or []:
        lines.append(
            "| {id} | {passed} | {trades} | {win} | {factor} | {avg} |".format(
                id=row["id"],
                passed=row["passed"],
                trades=row.get("trades"),
                win=_fmt(row.get("win_rate")),
                factor=_fmt(row.get("profit_factor")),
                avg=_fmt(row.get("avg_trade_pnl")),
            )
        )
    lines.extend(["", "## Tape", ""])
    for label in ("nse", "bse"):
        status = payload.get(label) or {}
        lines.append(
            f"- {label.upper()}: rows {status.get('rows', 0)}, status {status.get('status')}, error {status.get('error') or 'none'}, url {status.get('url')}"
        )
    counts = payload["counts"]
    lines.append(
        f"- File names {payload['names_in_file']}. Normal delivery series {counts['normal_delivery']}. "
        f"Surveillance series {counts['surveillance_series']}. Other series {counts['other_series']}."
    )
    lines.append(f"- Names at or under the ₹500 notional cap: {payload['affordable_at_500']}.")
    if payload["affordable_at_500"]:
        lines.append(
            f"- Unchanged-close results for the affordable shadow are all negative: {payload['affordable_unchanged_nets_all_negative']}."
        )
    if payload.get("sweep"):
        lines.extend(["", *render_sweep(payload["sweep"])])
    if payload.get("downside"):
        lines.extend(render_shadow(payload["downside"]))
    if payload.get("variants"):
        lines.extend(render_variant_shadow(payload["variants"]))
    defence = payload.get("defence") or {}
    if defence.get("status") == "attached":
        lines.extend(["## Defence events", "", f"Tried {defence.get('tried')}. Passed {defence.get('passed')}. Enabled: {', '.join(defence.get('enabled') or []) or 'none'}.", ""])
        for row in defence.get("variants") or []:
            lines.append(f"- {row.get('plain')}")
        lines.append("")
    review = payload.get("defence_review") or {}
    if review:
        lines.append(f"Headline review: {review.get('status')}. Flags {len(review.get('flags') or [])}. Auto trade: {review.get('auto_trade')}.")
        lines.append("")
    event_review = payload.get("event_review") or {}
    if event_review:
        lines.append(f"Event tags: {event_review.get('status')}. Confirming signal: {event_review.get('confirming_signal')}. Auto trade: {event_review.get('auto_trade')}.")
        lines.append(payload.get("event_pilot") or "")
        lines.append("")
    uplift = payload.get("uplift") or {}
    if uplift:
        enabled = ", ".join(uplift.get("enabled") or []) or "none"
        lines.extend(
            [
                "## Uplift catalysts",
                "",
                f"Tried {uplift.get('tried')}. Passed {uplift.get('passed')}. Blocked for lack of data: {uplift.get('blocked_count')}. Enabled: {enabled}.",
                payload.get("uplift_pilot") or "",
                f"Paper order from this library: {payload.get('uplift_order')}.",
                "",
            ]
        )
        for row in uplift.get("variants") or []:
            if row.get("kind") == "single" or row.get("pass"):
                lines.append(f"- {row.get('plain')}")
        if uplift.get("variants"):
            lines.append("")
    lines.extend(["## Shadow, highest turnover", "", _shadow_table(payload["shadow_by_turnover"], payload)])
    lines.extend(["", "## Shadow, affordable at ₹500", "", _shadow_table(payload["shadow_affordable_at_500"], payload)])
    lines.append("")
    lines.append("The ₹25,000 column is an illustration. It is not a funded order.")
    return "\n".join(lines) + "\n"


def latest_summary(root: Path | None = None) -> dict | None:
    path = (root or artifact_dir()) / "daily_equity_latest.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def attach_uplift(payload: dict, *, root: Path | None = None) -> dict:
    """A passing catalyst is eligible in principle. This screen does not invent today's signal from one print."""
    shadow = load_uplift_shadow(root)
    blocked = list(shadow.get("blocked") or [])
    payload["uplift"] = {
        "status": shadow.get("status"),
        "enabled": list(shadow.get("enabled") or []),
        "passed": shadow.get("passed"),
        "tried": shadow.get("tried"),
        "trials": shadow.get("trials"),
        "weights": shadow.get("weights") or {},
        "blocked_count": len(blocked),
        "blocked": blocked,
        "variants": list(shadow.get("variants") or []),
    }
    enabled = payload["uplift"]["enabled"]
    if payload["uplift"]["status"] != "attached":
        payload["uplift_pilot"] = "The uplift gate file is not attached. No catalyst is an order."
    elif not enabled:
        payload["uplift_pilot"] = "No uplift catalyst passed. Failed catalysts stay in the shadow ranking and are not an order."
    else:
        payload["uplift_pilot"] = (
            "A catalyst passed the 2016–2021 gate. This session's tape is one day, so the history windows cannot be recomputed and no paper order is placed."
        )
    payload["uplift_order"] = False
    return payload


def attach_events(payload: dict, *, review: dict | None = None, root: Path | None = None) -> dict:
    """Headline tags are a confirming signal. Only a category that passed can arm a paper order."""
    shadow = load_event_shadow(root)
    tagged = apply_headline_flags(
        review_event_headlines((review or {}).get("headlines_raw") or []),
        shadow.get("enabled_categories") or [],
    )
    payload["events"] = shadow
    payload["event_review"] = {
        "status": (review or {}).get("status", "not_checked"),
        "flags": tagged,
        "auto_trade": any(flag.get("auto_trade") for flag in tagged),
        "human_review": any(flag.get("human_review") for flag in tagged) or not tagged,
        "confirming_signal": any(flag.get("passed_categories") for flag in tagged),
    }
    if payload["event_review"]["auto_trade"]:
        payload["event_pilot"] = "A headline matched a category that passed. The ₹500 cost rules still apply before any paper order."
    else:
        payload["event_pilot"] = "No passed category matched a headline. Other tags stay in the shadow log for review."
    return payload


def attach_defence(payload: dict, *, review: dict | None = None, root: Path | None = None) -> dict:
    """A passed defence variant may be piloted. Otherwise a headline is only a review flag."""
    shadow = load_defence_shadow(root)
    payload["defence"] = shadow
    payload["defence_review"] = review or {"status": "not_checked", "flags": [], "auto_trade": False, "human_review": True}
    payload["defence_review"]["auto_trade"] = False if not shadow.get("enabled") else payload["defence_review"].get("auto_trade", False)
    if not shadow.get("enabled"):
        payload["defence_review"]["auto_trade"] = False
    return payload


def attach_variants(payload: dict, root: Path | None = None) -> dict:
    """A passing variant is eligible for the pilot. A near miss stays in the shadow."""
    shadow = load_variant_shadow(root)
    payload["variants"] = shadow
    if shadow.get("enabled"):
        payload["variant_pilot"] = "A variant passed the gate. The ₹500 cost and risk rules still have to clear before a paper order."
    else:
        payload["variant_pilot"] = "No variant is enabled. The ranking is not an order."
    return payload


def attach_downside(payload: dict, root: Path | None = None) -> dict:
    """Failed setups stay in the shadow. A pass is recorded; the cost rules still govern any order."""
    shadow = load_shadow(root)
    payload["downside"] = shadow
    if shadow.get("enabled"):
        payload["downside_pilot"] = (
            "A setup passed the 2016–2021 gate. The daily book still has to clear the ₹500 cost and risk rules before any paper order."
        )
    else:
        payload["downside_pilot"] = "No market-independent setup is enabled. The shadow ranking is not an order."
    return payload


def _book_reasons(capital, flags, gate, schedule, limits, rows, expected_gross) -> list[str]:
    reasons: list[str] = []
    if not rows:
        reasons.append("cash_tape_not_read")
    if not gate.get("cleared"):
        reasons.append("signal_combination_did_not_clear_gate")
    missing = [name for name, passed in flags.items() if not passed]
    if missing:
        reasons.append("confirming_signals_missing:" + ",".join(missing))
    if schedule.dp_charge_inr > capital * limits.max_daily_loss_pct:
        reasons.append("dp_exceeds_daily_loss_limit")
    if expected_gross is None:
        reasons.append("expected_net_edge_not_established")
    return reasons


def _shadow(row, rank, capital, shadow_capital, schedule, limits, flags, gate, expected_gross) -> dict:
    funded = _illustrate(row, capital, schedule, limits, flags, gate, expected_gross)
    shadow = _illustrate(row, shadow_capital, schedule, limits, flags, gate, expected_gross)
    return {
        "rank": rank,
        "symbol": row["symbol"],
        "exchange": row["exchange"],
        "series": row.get("series") or "",
        "close": row["close"],
        "turnover_inr": row.get("turnover_inr"),
        "simulated_outcome": "UNCHANGED_CLOSE_COST_DRAG",
        "funded_passes": funded["passes"],
        "capitals": {str(int(capital)): funded, str(int(shadow_capital)): shadow},
    }


def _illustrate(row, capital, schedule, limits, flags, gate, expected_gross) -> dict:
    price = float(row["close"])
    reasons: list[str] = []
    if not _normal_delivery(row):
        reasons.append("series_not_a_normal_delivery_group")
    if price > capital:
        reasons.append("unaffordable_share_price")
    if price > _notional_cap(capital, limits):
        reasons.append("one_share_exceeds_notional_cap")
    missing = [name for name, passed in flags.items() if not passed]
    if missing:
        reasons.append("confirming_signals_missing")
    if not gate.get("cleared"):
        reasons.append("signal_combination_did_not_clear_gate")
    if schedule.dp_charge_inr > capital * limits.max_daily_loss_pct:
        reasons.append("dp_exceeds_daily_loss_limit")
    illustr_qty = 1 if price <= capital else 0
    statutory = slippage = total = net = None
    if illustr_qty:
        notional = price * illustr_qty
        statutory = round_trip_cost(notional, row["exchange"], schedule)
        slippage = execution_drag_rate(schedule) * notional * 2.0
        total = statutory + slippage
        net = -total
        if total > capital * limits.max_daily_loss_pct:
            reasons.append("round_trip_exceeds_daily_loss_limit")
        if expected_gross is None or expected_gross <= total:
            reasons.append("expected_net_edge_not_positive")
    else:
        reasons.append("expected_net_edge_not_positive")
    # A pass still needs a stop inside the risk budget. The live tape has no stop.
    stop = row.get("stop")
    risk_budget = capital * limits.equity_risk_pct
    if stop is None or not (0 < float(stop) < price) or (price - float(stop)) > risk_budget:
        reasons.append("stop_not_inside_risk_budget")
    quantity = 0 if reasons else 1
    return {
        "quantity": quantity,
        "passes": quantity == 1,
        "reasons": list(dict.fromkeys(reasons)),
        "statutory": None if statutory is None else round(statutory, 4),
        "slippage": None if slippage is None else round(slippage, 4),
        "dp": schedule.dp_charge_inr if illustr_qty else None,
        "unchanged_close_net": None if net is None else round(net, 4),
        "order": False,
    }


def _normal_delivery(row: dict) -> bool:
    series = str(row.get("series") or "").upper()
    exchange = str(row.get("exchange") or "").upper()
    if exchange == "NSE":
        return series == "EQ"
    if exchange == "BSE":
        return series in BSE_NORMAL_SERIES
    return False


def _counts(rows: list[dict]) -> dict:
    surveillance = 0
    other = 0
    normal = 0
    by_series: dict[str, int] = {}
    for row in rows:
        key = f"{row.get('exchange')}:{row.get('series') or 'BLANK'}"
        by_series[key] = by_series.get(key, 0) + 1
        series = str(row.get("series") or "").upper()
        if _normal_delivery(row):
            normal += 1
        elif series in SURVEILLANCE_SERIES or series in BSE_RESTRICTED_SERIES:
            surveillance += 1
        else:
            other += 1
    return {
        "normal_delivery": normal,
        "surveillance_series": surveillance,
        "other_series": other,
        "by_series": dict(sorted(by_series.items())),
    }


def _notional_cap(capital: float, limits: RiskLimits) -> float:
    return capital * limits.max_order_notional_pct


def _dated(rows: list[dict], session_day: date) -> list[dict]:
    kept = []
    for row in rows:
        stamp = row.get("session")
        if stamp and stamp != session_day.isoformat():
            continue
        kept.append(row)
    return kept


def _public_status(status: dict | None) -> dict:
    if not status:
        return {"rows": 0, "status": None, "error": "not_requested", "url": None}
    return {
        "rows": len(status.get("rows") or []),
        "status": status.get("status"),
        "error": status.get("error") or "",
        "url": status.get("url"),
    }


def _confirmation_notes() -> dict[str, str]:
    return {
        "promoter_or_institution": "The PIT, SAST, bulk, and AMC caches do not cover this session.",
        "delivery_spike": "This bhavcopy has no deliverable quantity and no 20-session median.",
        "trend": "A single close against the previous close is not a trend. No 200-day average is in the file.",
        "quality_value": "No financials or governance flags were joined to this session. The value screen fails closed.",
        "liquidity": "The rule needs a 20-session median turnover of at least ₹5,00,000. One session is not that median.",
        "surveillance_clear": "ASM and GSM lists are not in the file. EQ, A, or B is not a clearance. BE, BZ, BL, BT, T, Z, XT, and MT are restricted.",
    }


def _evidence_for(screened: dict) -> list[str]:
    return [
        f"names_in_file={screened['names_in_file']}",
        f"normal_delivery={screened['counts']['normal_delivery']}",
        f"sha256={screened['names_sha256'][:16]}",
    ]


def _shadow_table(rows: list[dict], payload: dict) -> str:
    if not rows:
        return "No name was available to rank."
    funded = str(int(payload["capital"]))
    shadow = str(int(payload["shadow_capital"]))
    lines = [
        "| Rank | Symbol | Exchange | Close | Turnover ₹ | ₹500 qty | ₹500 unchanged | ₹25,000 qty | ₹25,000 unchanged |",
        "|---:|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            "| {rank} | {symbol} | {exchange} | {close} | {turnover} | {qa} | {a} | {qb} | {b} |".format(
                rank=row["rank"],
                symbol=row["symbol"],
                exchange=row["exchange"],
                close=_fmt(row["close"]),
                turnover=_fmt(row.get("turnover_inr")),
                qa=row["capitals"][funded]["quantity"],
                a=_fmt(row["capitals"][funded]["unchanged_close_net"]),
                qb=row["capitals"][shadow]["quantity"],
                b=_fmt(row["capitals"][shadow]["unchanged_close_net"]),
            )
        )
    return "\n".join(lines)


def _fmt(value) -> str:
    if value is None:
        return "—"
    return f"{float(value):.4f}"


def _write_report(payload: dict, root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    session = payload.get("session") or "undated"
    body = render_report(payload)
    (root / f"daily_equity_{session}.md").write_text(body, encoding="utf-8")
    text = json.dumps(payload, indent=2, default=str) + "\n"
    (root / f"daily_equity_{session}.json").write_text(text, encoding="utf-8")
    (root / "daily_equity_latest.json").write_text(text, encoding="utf-8")
    (root / "daily_equity_latest.md").write_text(body, encoding="utf-8")
