"""Daily WealthNest paper book for the direct-plan trend rule.

Signal on closed session D. A new buy or sale fills at the next published AMFI NAV
strictly after D. A switch buys the other fund at the next published NAV of that
fund strictly after the sale NAV date. Stamp duty is 0.005% of a purchase on or
after 2020-07-01. No DP, no STT, no invented exit load.

The job is idempotent for a session that is already complete. A pending order is
filled if a later NAV has arrived, and a second buy is not scheduled while one
is still pending. Bad data, a kill switch, live mode, or capital outside
(0, 500] halts the session: no new order and no fill.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.orm.attributes import flag_modified

from setu.config import Settings, get_settings
from setu.data.amfi import AmfiFetchError, fetch_navall, fetch_recent, series_for
from setu.data.calendar import calendar_covers, expected_last_session
from setu.data.market import _extract
from setu.db.models import AuditLog, MfDecision, SystemHealth
from setu.db.session import init_db, make_engine, session_factory
from setu.execution.live_gate import LiveTradingDisabled, assert_paper_runtime
from setu.execution.paper import kill_switch_engaged
from setu.jobs.acquire import cache_dir
from setu.jobs.backup import backup_database
from setu.monitoring.alerts import Alert, AlertHook
from setu.paths import artifact_dir, data_dir
from setu.quant.indicators import enrich
from setu.strategy.mf_trend import (
    INDEX_SCHEME,
    LIQUID_SCHEME,
    MAX_INDEX_NAV_AGE_DAYS,
    MAX_INDEX_NAV_STEP,
    MAX_LIQUID_NAV_AGE_DAYS,
    MAX_LIQUID_NAV_STEP,
    STAMP_DUTY_FROM,
    STAMP_DUTY_RATE,
    STRATEGY_ID,
    check_mf_capital,
    scheme_name,
    trend_signal,
)
from setu.timeutil import as_ist, now_ist, utcnow

logger = logging.getLogger("setu.mf")


class FetchError(RuntimeError):
    pass


@dataclass
class MfState:
    cash: float
    index_units: float = 0.0
    liquid_units: float = 0.0
    pending: list[dict] = field(default_factory=list)
    costs: float = 0.0


@dataclass
class MarketView:
    session: date
    asof: date
    nifty_close: float | None
    nifty_date: date | None
    dma200: float | None
    index_navs: list[tuple[date, float]]
    liquid_navs: list[tuple[date, float]]
    kill_switch: bool = False
    trading_mode: str = "paper"
    live_trading_enabled: bool = False
    starting_capital: float = 500.0
    calendar_covers: bool = True
    nifty_source: str = ""
    nav_source: str = ""
    data_label: str = "MARKET"
    fetch_error: str = ""


@dataclass
class StepResult:
    session: date
    asof: date
    signal: str | None
    halted: bool
    reasons: list[str]
    cash: float
    index_units: float
    liquid_units: float
    equity: float | None
    costs: float
    orders: list[dict]
    pending: list[dict]
    index_nav: float | None
    index_nav_date: date | None
    liquid_nav: float | None
    liquid_nav_date: date | None
    nifty_close: float | None
    dma200: float | None
    data_label: str
    nifty_source: str
    nav_source: str
    detail: dict


def paper_step(state: MfState, market: MarketView) -> StepResult:
    index_series = _upto(market.index_navs, market.asof)
    liquid_series = _upto(market.liquid_navs, market.asof)
    reasons = _halt_reasons(market, index_series, liquid_series)
    signal = _signal_or_none(market, reasons)
    index_mark = _mark(index_series, market.asof)
    liquid_mark = _mark(liquid_series, market.asof)
    detail = {
        "index_step": _step_info(index_series),
        "liquid_step": _step_info(liquid_series),
        "signal_rule": "close > dma200 -> 119063 else 103734",
    }
    if reasons:
        if any(reason.startswith("index_nav") for reason in reasons):
            index_mark = None
        if any(reason.startswith("liquid_nav") for reason in reasons):
            liquid_mark = None
        return _result(
            market,
            signal,
            True,
            reasons,
            state,
            list(state.pending),
            index_mark,
            liquid_mark,
            detail,
        )
    cash, index_units, liquid_units, costs, orders, pending = _trade(state, market.session, signal, index_series, liquid_series)
    traded = MfState(cash, index_units, liquid_units, pending, costs)
    return _result(market, signal, False, [], traded, orders, index_mark, liquid_mark, detail)


def run_daily(
    settings: Settings | None = None,
    moment: datetime | None = None,
    *,
    snapshot: MarketView | None = None,
    factory: sessionmaker[Session] | None = None,
    retries: tuple[int, ...] = (0, 2, 4),
    sleep=time.sleep,
    write_report: bool | None = None,
    backup: bool | None = None,
) -> dict:
    settings = settings or get_settings()
    moment = as_ist(moment or now_ist())
    if factory is None:
        engine = make_engine(settings.database_url)
        init_db(engine)
        factory = session_factory(engine)
    session_day = expected_last_session(moment)
    asof = moment.date()
    hook = AlertHook(settings.alert_email, settings.telegram_bot_token, settings.telegram_chat_id)
    try:
        assert_paper_runtime(settings.trading_mode, settings.live_trading_enabled)
    except LiveTradingDisabled:
        logger.warning("mf paper refused because the process is not in paper mode")

    with factory() as db:
        existing = db.scalar(
            select(MfDecision).where(
                MfDecision.session_date == session_day,
                MfDecision.strategy_id == STRATEGY_ID,
            )
        )
        if existing is not None and (existing.halted or not _has_pending(existing.orders)):
            payload = _public(existing, idempotent=True)
            db.add(AuditLog(action="mf_decision", actor="system", detail={"idempotent": True, **payload}))
            db.commit()
            logger.info(
                "mf decision idempotent session=%s",
                session_day.isoformat(),
                extra={"event": "mf_decision", "component": "wealthnest"},
            )
            return payload

    if snapshot is None:
        try:
            snapshot = load_market(session_day, asof, retries=retries, sleep=sleep)
        except FetchError as exc:
            logger.warning("mf data fetch failed after retries: %s", exc.__class__.__name__)
            snapshot = _empty_view(session_day, asof, f"{exc}")
            hook.send(Alert("error", "WealthNest data fetch failed", "fetch_failed"))
    snapshot.session = session_day
    snapshot.asof = asof
    snapshot.trading_mode = settings.trading_mode
    snapshot.live_trading_enabled = settings.live_trading_enabled
    snapshot.starting_capital = settings.starting_equity
    snapshot.calendar_covers = calendar_covers(session_day)
    snapshot.kill_switch = snapshot.kill_switch or kill_switch_engaged(factory)

    with factory() as db:
        existing = db.scalar(
            select(MfDecision).where(
                MfDecision.session_date == session_day,
                MfDecision.strategy_id == STRATEGY_ID,
            )
        )
        state = _state_from(existing) if existing is not None else _carried_state(db, session_day, settings.starting_equity)
        result = paper_step(state, snapshot)
        row = _persist(db, existing, result)
        payload = _public(row, idempotent=False)
        db.add(AuditLog(action="mf_decision", actor="system", detail=payload))
        db.add(
            SystemHealth(
                component="mf_paper",
                status="halted" if result.halted else "ok",
                detail=",".join(result.reasons) if result.reasons else "paper",
                checked_at=utcnow(),
            )
        )
        db.commit()
    logger.info(
        "mf decision session=%s signal=%s halted=%s equity=%s",
        payload["session"],
        payload["signal"],
        payload["halted"],
        payload["equity"],
        extra={"event": "mf_decision", "component": "wealthnest"},
    )
    if result.halted:
        hook.send(Alert("error", "WealthNest paper halted", ",".join(result.reasons) or "halted"))
    if write_report is None:
        write_report = snapshot.data_label == "MARKET"
    if write_report and snapshot.data_label == "MARKET":
        _write_report(payload)
    if backup is None:
        backup = snapshot.data_label == "MARKET"
    if backup:
        payload["backup"] = backup_database(settings.database_url, data_dir() / "backups", hook)
    return payload


def load_market(
    session: date,
    asof: date,
    *,
    retries: tuple[int, ...] = (0, 2, 4),
    sleep=time.sleep,
    cache=None,
) -> MarketView:
    last: FetchError | None = None
    for delay in retries:
        if delay:
            sleep(delay)
        try:
            return _load_once(session, asof, cache or cache_dir())
        except FetchError as exc:
            last = exc
            logger.warning("mf fetch retry failed: %s", exc)
    assert last is not None
    raise last


def _load_once(session: date, asof: date, cache) -> MarketView:
    close, dma, nifty_source = _load_nifty(session, cache)
    start = session - timedelta(days=21)
    end = asof if asof >= session else session
    try:
        frame = fetch_recent(cache, (INDEX_SCHEME, LIQUID_SCHEME), start, end)
        latest = fetch_navall((INDEX_SCHEME, LIQUID_SCHEME))
    except AmfiFetchError as exc:
        raise FetchError(str(exc)) from exc
    if latest:
        extra = pd.DataFrame(latest)
        frame = pd.concat([frame, extra], ignore_index=True)
        frame = frame.drop_duplicates(["scheme", "day"], keep="last")
        target = cache / "amfi_recent.pkl"
        have = pd.read_pickle(target) if target.exists() else pd.DataFrame(columns=["scheme", "day", "nav"])
        combined = pd.concat([have, extra], ignore_index=True)
        combined = combined.drop_duplicates(["scheme", "day"], keep="last").sort_values(["scheme", "day"])
        combined.to_pickle(target)
    return MarketView(
        session=session,
        asof=asof,
        nifty_close=close,
        nifty_date=session if close is not None else None,
        dma200=dma,
        index_navs=_points(frame, INDEX_SCHEME),
        liquid_navs=_points(frame, LIQUID_SCHEME),
        nifty_source=nifty_source,
        nav_source="amfi_recent+navall" if latest else "amfi_recent",
        data_label="MARKET",
    )


def _load_nifty(session: date, cache) -> tuple[float | None, float | None, str]:
    fresh_error: FetchError | None = None
    fresh: tuple[float | None, float | None] | None = None
    try:
        fresh = _yahoo_nifty(session)
    except FetchError as exc:
        fresh_error = exc
    if fresh is not None:
        return fresh[0], fresh[1], "yfinance:^NSEI"
    cached = _cache_nifty(session, cache)
    if cached is not None:
        return cached[0], cached[1], cached[2]
    if fresh_error is not None:
        raise fresh_error
    return None, None, "nifty_missing"


def _yahoo_nifty(session: date) -> tuple[float | None, float | None] | None:
    import yfinance as yf

    start = session - timedelta(days=420)
    end = session + timedelta(days=1)
    try:
        downloaded = yf.download(
            "^NSEI",
            start=start.isoformat(),
            end=end.isoformat(),
            auto_adjust=False,
            progress=False,
        )
    except Exception as exc:
        raise FetchError(f"yfinance:{exc.__class__.__name__}") from exc
    frame = _nifty_frame(downloaded)
    if frame is None or frame.empty or session not in list(frame.index):
        return None
    enriched = enrich(frame)
    row = enriched.loc[session]
    close = row["close"]
    dma = row["dma200"]
    close_v = None if close != close else float(close)
    dma_v = None if dma != dma else float(dma)
    return close_v, dma_v


def _nifty_frame(downloaded: pd.DataFrame) -> pd.DataFrame | None:
    """Yahoo currently returns field names on column level 0 and the ticker on level 1."""
    frame = _extract(downloaded, "^NSEI", True)
    if frame is None and isinstance(getattr(downloaded, "columns", None), pd.MultiIndex):
        if "^NSEI" in downloaded.columns.get_level_values(-1):
            frame = downloaded.xs("^NSEI", axis=1, level=-1).copy()
            frame = frame.rename(columns={col: str(col).lower().replace(" ", "_") for col in frame.columns})
            needed = ["open", "high", "low", "close", "volume"]
            if any(col not in frame.columns for col in needed):
                return None
            frame = frame[needed].dropna(subset=["close"])
            frame.index = pd.to_datetime(frame.index).date
            frame = frame[~pd.Index(frame.index).duplicated(keep="last")]
    return frame


def _cache_nifty(session: date, cache) -> tuple[float, float | None, str] | None:
    from setu.backtest.book import _prepare

    path = cache / "prices_n200_2006_20261021.pkl"
    if not path.exists():
        return None
    payload = pd.read_pickle(path)
    frame = payload["frames"]["^NSEI"]
    prepared = _prepare(frame)
    if session not in prepared.index:
        return None
    row = prepared.loc[session]
    close = row["close"]
    dma = row["dma200"] if "dma200" in row.index else None
    if close != close:
        return None
    dma_v = None if dma is None or dma != dma else float(dma)
    return float(close), dma_v, "cache:prices_n200_2006_20261021.pkl"


def _empty_view(session: date, asof: date, error: str) -> MarketView:
    return MarketView(
        session=session,
        asof=asof,
        nifty_close=None,
        nifty_date=None,
        dma200=None,
        index_navs=[],
        liquid_navs=[],
        data_label="MARKET",
        fetch_error=error,
        nifty_source="fetch_failed",
        nav_source="fetch_failed",
    )


def _halt_reasons(market: MarketView, index_series, liquid_series) -> list[str]:
    reasons: list[str] = []
    if market.fetch_error:
        reasons.append("fetch_failed")
    if market.trading_mode != "paper" or market.live_trading_enabled:
        reasons.append("live_mode")
    if market.kill_switch:
        reasons.append("kill_switch")
    reasons.extend(check_mf_capital(market.starting_capital))
    if not market.calendar_covers:
        reasons.append("holiday_calendar_gap")
    if market.nifty_date is None or market.nifty_close is None or market.nifty_close != market.nifty_close or market.nifty_close <= 0:
        reasons.append("nifty_missing")
    elif market.nifty_date != market.session:
        reasons.append("nifty_stale")
    if market.dma200 is None or market.dma200 != market.dma200 or market.dma200 <= 0:
        reasons.append("dma_missing")
    reasons.extend(_nav_reasons(index_series, "index", market.session, MAX_INDEX_NAV_STEP, MAX_INDEX_NAV_AGE_DAYS))
    reasons.extend(_nav_reasons(liquid_series, "liquid", market.session, MAX_LIQUID_NAV_STEP, MAX_LIQUID_NAV_AGE_DAYS))
    return reasons


def _nav_reasons(series, name: str, session: date, max_step: float, max_age: int) -> list[str]:
    reasons: list[str] = []
    if not series:
        return [f"{name}_nav_missing"]
    if any(nav != nav or nav <= 0 for _, nav in series):
        reasons.append(f"{name}_nav_non_positive")
    last_day, last_nav = series[-1]
    if len(series) >= 2:
        prev = series[-2][1]
        if prev > 0 and abs(last_nav / prev - 1.0) > max_step + 1e-12:
            reasons.append(f"{name}_nav_jump")
    if (session - last_day).days > max_age:
        reasons.append(f"{name}_nav_stale")
    return reasons


def _signal_or_none(market: MarketView, reasons: list[str]) -> str | None:
    blocked = {"nifty_missing", "nifty_stale", "dma_missing", "fetch_failed"}
    if blocked.intersection(reasons):
        return None
    try:
        return trend_signal(market.nifty_close, market.dma200)  # type: ignore[arg-type]
    except Exception:
        return None


def _trade(state, session, signal, index_series, liquid_series):
    cash = state.cash
    index_units = state.index_units
    liquid_units = state.liquid_units
    costs = state.costs
    done, pending, cash, index_units, liquid_units, costs = _drain(
        list(state.pending), cash, index_units, liquid_units, costs, index_series, liquid_series
    )
    if pending or signal is None:
        return cash, index_units, liquid_units, costs, done + pending, pending
    target = INDEX_SCHEME if signal == "index" else LIQUID_SCHEME
    other = LIQUID_SCHEME if signal == "index" else INDEX_SCHEME
    other_units = liquid_units if signal == "index" else index_units
    target_units = index_units if signal == "index" else liquid_units
    fresh: list[dict] = []
    if other_units > 0:
        fresh.append(_sell_order(session, other, other_units, target))
    elif target_units <= 0 and cash > 0:
        fresh.append(_buy_order(session, target, cash, session))
    if not fresh:
        return cash, index_units, liquid_units, costs, done, []
    extra_done, extra_pending, cash, index_units, liquid_units, costs = _drain(
        fresh, cash, index_units, liquid_units, costs, index_series, liquid_series
    )
    orders = done + extra_done + extra_pending
    return cash, index_units, liquid_units, costs, orders, extra_pending


def _drain(queue, cash, index_units, liquid_units, costs, index_series, liquid_series):
    done: list[dict] = []
    pending: list[dict] = []
    followups: list[dict] = []
    for order in queue:
        outcome = _try_fill(order, cash, index_units, liquid_units, costs, index_series, liquid_series)
        if outcome is None:
            pending.append(order)
            continue
        done.append(outcome[0])
        cash, index_units, liquid_units, costs = outcome[1], outcome[2], outcome[3], outcome[4]
        if outcome[5] is not None:
            followups.append(outcome[5])
    if followups:
        more_done, more_pending, cash, index_units, liquid_units, costs = _drain(
            followups, cash, index_units, liquid_units, costs, index_series, liquid_series
        )
        done.extend(more_done)
        pending.extend(more_pending)
    return done, pending, cash, index_units, liquid_units, costs


def _try_fill(order, cash, index_units, liquid_units, costs, index_series, liquid_series):
    scheme = int(order["scheme"])
    series = index_series if scheme == INDEX_SCHEME else liquid_series
    after = date.fromisoformat(order["fill_after"])
    nxt = next((pair for pair in series if pair[0] > after), None)
    if nxt is None:
        return None
    nav_day, nav = nxt
    if order["side"] == "sell":
        held = index_units if scheme == INDEX_SCHEME else liquid_units
        sold = min(held, float(order["units"]))
        if sold <= 0:
            return ({**order, "status": "rejected", "reason": "no_units"}, cash, index_units, liquid_units, costs, None)
        proceeds = sold * nav
        if scheme == INDEX_SCHEME:
            index_units -= sold
        else:
            liquid_units -= sold
        cash += proceeds
        filled = {
            **order,
            "status": "filled",
            "units": sold,
            "nav": nav,
            "nav_date": nav_day.isoformat(),
            "notional": proceeds,
            "stamp": 0.0,
            "simulated": True,
            "broker_confirmed": False,
        }
        follow = None
        if order.get("switch_to"):
            follow = _buy_order(_as_date(order["session"]), int(order["switch_to"]), proceeds, nav_day)
        return filled, cash, index_units, liquid_units, costs, follow
    spend = min(float(order["notional"]), cash)
    if spend <= 0 or nav <= 0:
        return ({**order, "status": "rejected", "reason": "no_cash"}, cash, index_units, liquid_units, costs, None)
    duty = spend * STAMP_DUTY_RATE if nav_day >= STAMP_DUTY_FROM else 0.0
    bought = (spend - duty) / nav
    if scheme == INDEX_SCHEME:
        index_units += bought
    else:
        liquid_units += bought
    cash -= spend
    costs += duty
    filled = {
        **order,
        "status": "filled",
        "units": bought,
        "nav": nav,
        "nav_date": nav_day.isoformat(),
        "notional": spend,
        "stamp": duty,
        "simulated": True,
        "broker_confirmed": False,
    }
    return filled, cash, index_units, liquid_units, costs, None


def _buy_order(session: date, scheme: int, notional: float, fill_after: date) -> dict:
    return {
        "client_order_id": f"mf:{STRATEGY_ID}:{session.isoformat()}:buy:{scheme}:{fill_after.isoformat()}",
        "session": session.isoformat(),
        "side": "buy",
        "scheme": scheme,
        "scheme_name": scheme_name(scheme),
        "status": "pending",
        "fill_after": fill_after.isoformat(),
        "notional": notional,
        "units": None,
        "nav": None,
        "nav_date": None,
        "stamp": None,
        "simulated": True,
        "broker_confirmed": False,
    }


def _sell_order(session: date, scheme: int, units: float, switch_to: int) -> dict:
    return {
        "client_order_id": f"mf:{STRATEGY_ID}:{session.isoformat()}:sell:{scheme}:{session.isoformat()}",
        "session": session.isoformat(),
        "side": "sell",
        "scheme": scheme,
        "scheme_name": scheme_name(scheme),
        "status": "pending",
        "fill_after": session.isoformat(),
        "units": units,
        "notional": None,
        "nav": None,
        "nav_date": None,
        "stamp": 0.0,
        "switch_to": switch_to,
        "simulated": True,
        "broker_confirmed": False,
    }


def _result(market, signal, halted, reasons, state, orders, index_mark, liquid_mark, detail) -> StepResult:
    equity = _equity(state, index_mark, liquid_mark)
    return StepResult(
        session=market.session,
        asof=market.asof,
        signal=signal,
        halted=halted,
        reasons=reasons,
        cash=state.cash,
        index_units=state.index_units,
        liquid_units=state.liquid_units,
        equity=equity,
        costs=state.costs,
        orders=orders,
        pending=[order for order in orders if order.get("status") == "pending"],
        index_nav=None if index_mark is None else index_mark[1],
        index_nav_date=None if index_mark is None else index_mark[0],
        liquid_nav=None if liquid_mark is None else liquid_mark[1],
        liquid_nav_date=None if liquid_mark is None else liquid_mark[0],
        nifty_close=market.nifty_close,
        dma200=market.dma200,
        data_label=market.data_label,
        nifty_source=market.nifty_source,
        nav_source=market.nav_source,
        detail=detail,
    )


def _equity(state: MfState, index_mark, liquid_mark) -> float | None:
    equity = state.cash
    if state.index_units:
        if index_mark is None:
            return None
        equity += state.index_units * index_mark[1]
    if state.liquid_units:
        if liquid_mark is None:
            return None
        equity += state.liquid_units * liquid_mark[1]
    return equity


def _upto(series: list[tuple[date, float]], asof: date) -> list[tuple[date, float]]:
    return sorted((day, nav) for day, nav in series if day <= asof)


def _mark(series, asof: date):
    found = None
    for day, nav in series:
        if day <= asof and nav == nav and nav > 0:
            found = (day, nav)
    return found


def _step_info(series) -> dict | None:
    if len(series) < 2 or series[-2][1] <= 0:
        return None
    prev, last = series[-2], series[-1]
    return {
        "previous_date": prev[0].isoformat(),
        "previous_nav": prev[1],
        "last_date": last[0].isoformat(),
        "last_nav": last[1],
        "abs_change": abs(last[1] / prev[1] - 1.0),
    }


def _points(frame: pd.DataFrame, scheme: int) -> list[tuple[date, float]]:
    series = series_for(frame, scheme)
    out = []
    for day, nav in series.items():
        parsed = day if isinstance(day, date) and not hasattr(day, "hour") else day
        if hasattr(parsed, "date") and not isinstance(parsed, date):
            parsed = parsed.date()
        out.append((parsed, float(nav)))
    return sorted(out)


def _as_date(value) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _has_pending(orders) -> bool:
    return any(isinstance(order, dict) and order.get("status") == "pending" for order in (orders or []))


def _carried_state(db: Session, session_day: date, capital: float) -> MfState:
    previous = db.scalar(
        select(MfDecision)
        .where(MfDecision.strategy_id == STRATEGY_ID, MfDecision.session_date < session_day)
        .order_by(MfDecision.session_date.desc())
    )
    if previous is None:
        return MfState(cash=float(capital))
    return _state_from(previous)


def _state_from(row: MfDecision) -> MfState:
    pending = [dict(order) for order in (row.orders or []) if order.get("status") == "pending"]
    return MfState(row.cash, row.index_units, row.liquid_units, pending, row.costs or 0.0)


def _persist(db: Session, existing: MfDecision | None, result: StepResult) -> MfDecision:
    row = existing or MfDecision(session_date=result.session, strategy_id=STRATEGY_ID, created_at=utcnow())
    row.asof = result.asof
    row.signal = result.signal
    row.halted = result.halted
    row.reasons = list(result.reasons)
    row.cash = result.cash
    row.index_units = result.index_units
    row.liquid_units = result.liquid_units
    row.equity = result.equity
    row.costs = result.costs
    row.index_nav = result.index_nav
    row.index_nav_date = result.index_nav_date
    row.liquid_nav = result.liquid_nav
    row.liquid_nav_date = result.liquid_nav_date
    row.nifty_close = result.nifty_close
    row.dma200 = result.dma200
    row.orders = result.orders
    row.detail = result.detail
    row.data_label = result.data_label
    row.nifty_source = result.nifty_source
    row.nav_source = result.nav_source
    row.updated_at = utcnow()
    if existing is None:
        db.add(row)
    else:
        flag_modified(row, "orders")
        flag_modified(row, "reasons")
        flag_modified(row, "detail")
    db.flush()
    return row


def _public(row: MfDecision, *, idempotent: bool) -> dict:
    return {
        "id": row.id,
        "session": row.session_date.isoformat(),
        "asof": row.asof.isoformat(),
        "strategy_id": row.strategy_id,
        "signal": row.signal,
        "halted": row.halted,
        "reasons": list(row.reasons or []),
        "cash": row.cash,
        "index_units": row.index_units,
        "liquid_units": row.liquid_units,
        "equity": row.equity,
        "costs": row.costs,
        "index_nav": row.index_nav,
        "index_nav_date": None if row.index_nav_date is None else row.index_nav_date.isoformat(),
        "liquid_nav": row.liquid_nav,
        "liquid_nav_date": None if row.liquid_nav_date is None else row.liquid_nav_date.isoformat(),
        "nifty_close": row.nifty_close,
        "dma200": row.dma200,
        "orders": list(row.orders or []),
        "detail": row.detail or {},
        "data_label": row.data_label,
        "nifty_source": row.nifty_source,
        "nav_source": row.nav_source,
        "idempotent": idempotent,
        "simulated": True,
        "broker_confirmed": False,
        "live_order_sent": False,
    }


def _write_report(payload: dict) -> None:
    import json

    path = artifact_dir() / "mf_daily_report.md"
    twin = artifact_dir() / "mf_daily_report.json"
    generated = now_ist().isoformat()
    payload = {**payload, "generated_at": generated, "product": "WealthNest"}
    twin.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    lines = [
        "# WealthNest daily paper report",
        "",
        f"Generated {generated}. Simulated paper book. No live order was sent.",
        "",
        f"- Strategy: `{payload['strategy_id']}`",
        f"- Session: {payload['session']}",
        f"- As of: {payload['asof']}",
        f"- Data label: {payload['data_label']}",
        f"- Signal: {payload['signal']}",
        f"- Halted: {payload['halted']}",
        f"- Reasons: {', '.join(payload['reasons']) if payload['reasons'] else 'none'}",
        f"- Nifty close: {payload['nifty_close']}",
        f"- 200-day average: {payload['dma200']}",
        f"- Nifty source: {payload['nifty_source']}",
        f"- NAV source: {payload['nav_source']}",
        f"- Index NAV: {payload['index_nav']} on {payload['index_nav_date']}",
        f"- Liquid NAV: {payload['liquid_nav']} on {payload['liquid_nav_date']}",
        f"- Cash: {payload['cash']}",
        f"- Index units: {payload['index_units']}",
        f"- Liquid units: {payload['liquid_units']}",
        f"- Equity: {payload['equity']}",
        f"- Costs: {payload['costs']}",
        f"- Orders: {len(payload['orders'])}",
        "",
    ]
    if payload["orders"]:
        lines.append("| Order | Side | Scheme | Status | NAV date | NAV | Units | Stamp |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for order in payload["orders"]:
            lines.append(
                "| {client_order_id} | {side} | {scheme} | {status} | {nav_date} | {nav} | {units} | {stamp} |".format(**order)
            )
        lines.append("")
    lines.append("Stock strategies stay gated off until one passes the existing gate. This rule is not a new trial.")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
