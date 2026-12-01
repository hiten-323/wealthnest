from __future__ import annotations

import base64
import json
import re
import secrets
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from setu import __version__
from setu.config import Settings, get_settings, validate_settings
from setu.db.models import AuditLog, CorporateEvent, MfDecision, Order, Position, RiskEvent, StrategySignal, SystemHealth, TradeProposal
from setu.strategy.mf_trend import STRATEGY_ID, check_mf_capital
from setu.db.session import init_db, make_engine, session_factory
from setu.execution.paper import kill_switch_engaged, release_kill_switch, trigger_kill_switch
from setu.execution.paper import PaperBroker
from setu.paths import artifact_dir
from setu.jobs.cycle import phase_for
from setu.jobs.daily_equity import latest_summary
from setu.jobs.paper_pilot import latest_pilot
from setu.research.enablement import load_enabled_candidates
from setu.strategy.registry import REGISTRY
from setu.timeutil import now_ist


_FALLBACK_CARD: dict | None = None
CSRF_COOKIE = "setu_csrf"
_CSRF_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")
_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_ACTOR_MAX = 32


def _eq(presented: str, expected: str) -> bool:
    """Constant-time compare. Empty expected values never match."""
    if not presented or not expected:
        return False
    presented_b = presented.encode()
    expected_b = expected.encode()
    if len(presented_b) != len(expected_b):
        secrets.compare_digest(expected_b, expected_b)
        return False
    return secrets.compare_digest(presented_b, expected_b)


def _configured(settings: Settings) -> tuple[bool, bool]:
    basic = bool(settings.dashboard_username.strip()) and bool(settings.dashboard_password.strip())
    token = bool(settings.dashboard_token.strip())
    return basic, token


def _secret_values(settings: Settings) -> set[str]:
    values = {
        settings.dashboard_password.strip(),
        settings.dashboard_token.strip(),
        settings.operator_authorisation.strip(),
        settings.telegram_bot_token.strip(),
        settings.xai_api_key().strip(),
    }
    return {value for value in values if value}


def _redact(value: str, secret_values: set[str]) -> str:
    if value in secret_values:
        return "redacted"
    redacted = value
    for secret in secret_values:
        if len(secret) >= 8 and secret in redacted:
            redacted = redacted.replace(secret, "redacted")
    return redacted


def _basic_actor(settings: Settings) -> str:
    username = settings.dashboard_username.strip()
    secret_values = _secret_values(settings)
    if username and username not in secret_values:
        return username[:_ACTOR_MAX]
    return "operator"


def _token_actor(settings: Settings) -> str:
    label = settings.dashboard_actor.strip()
    secret_values = _secret_values(settings)
    if label and label not in secret_values and not any(len(secret) >= 8 and secret in label for secret in secret_values):
        return label[:_ACTOR_MAX]
    return "token-operator"


def _authenticate(request: Request, settings: Settings) -> str | None:
    """Return a non-secret actor id, or None when the request is not authenticated.

    Missing dashboard configuration fails closed. No default password or token is accepted.
    """
    basic_ok, token_ok = _configured(settings)
    if not basic_ok and not token_ok:
        return None
    header = request.headers.get("authorization", "")
    scheme, _, rest = header.partition(" ")
    scheme = scheme.lower()
    rest = rest.strip()
    if token_ok and scheme == "bearer":
        if _eq(rest, settings.dashboard_token.strip()):
            return _token_actor(settings)
        return None
    if basic_ok and scheme == "basic":
        try:
            decoded = base64.b64decode(rest, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None
        username, sep, password = decoded.partition(":")
        if not sep:
            return None
        if _eq(username, settings.dashboard_username.strip()) and _eq(password, settings.dashboard_password.strip()):
            return _basic_actor(settings)
        return None
    return None


def _denial_outcome(request: Request, settings: Settings) -> str:
    basic_ok, token_ok = _configured(settings)
    if not basic_ok and not token_ok:
        return "denied_unconfigured"
    if not request.headers.get("authorization", "").strip():
        return "denied_unauthenticated"
    return "denied_credentials"


def _csrf_supplied(request: Request, body: bytes) -> str:
    supplied = request.headers.get("x-csrf-token", "").strip()
    if supplied:
        return supplied
    content_type = request.headers.get("content-type", "")
    if "application/x-www-form-urlencoded" not in content_type:
        return ""
    parsed = parse_qs(body.decode("utf-8", errors="ignore"), keep_blank_values=True)
    values = parsed.get("csrf_token") or []
    return values[0] if values else ""


def _csrf_ok(request: Request, body: bytes) -> bool:
    expected = request.cookies.get(CSRF_COOKIE, "")
    supplied = _csrf_supplied(request, body)
    if not _CSRF_RE.fullmatch(expected) or not _CSRF_RE.fullmatch(supplied):
        return False
    return _eq(supplied, expected)


def _issue_csrf(request: Request) -> str:
    current = request.cookies.get(CSRF_COOKIE, "")
    if _CSRF_RE.fullmatch(current):
        request.state.csrf_set_cookie = False
        return current
    request.state.csrf_set_cookie = True
    return secrets.token_urlsafe(32)


def _audit(factory, settings: Settings, *, route: str, outcome: str, actor: str) -> None:
    """Write one operator audit row. The body, headers, and raw secrets are not stored."""
    secret_values = _secret_values(settings)
    safe_actor = _redact(actor, secret_values)[:_ACTOR_MAX] or "anonymous"
    if safe_actor in secret_values:
        safe_actor = "operator"
    safe_route = _redact(route, secret_values)[:256]
    safe_outcome = _redact(outcome, secret_values)[:64]
    detail = {
        "timestamp": now_ist().isoformat(),
        "route": safe_route,
        "outcome": safe_outcome,
        "actor": safe_actor,
    }
    session = factory()
    try:
        session.add(AuditLog(action="operator_action", actor=safe_actor, detail=detail))
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _static_path(path: str) -> bool:
    return path == "/static" or path.startswith("/static/")


def _fallback_card() -> dict:
    """Last-close units for a new ₹500 and ₹1,000 account. Missing prices stay unavailable."""
    global _FALLBACK_CARD
    if _FALLBACK_CARD is not None:
        return _FALLBACK_CARD
    try:
        import pandas as pd

        from setu.jobs.acquire import cache_dir
        from setu.strategy.fallback import fresh_account

        prices = pd.read_pickle(cache_dir() / "prices_n200_2006_20261021.pkl")["frames"]
        etf_path = cache_dir() / "etf_prices_2006_20261021.pkl"
        etf = dict(pd.read_pickle(etf_path)["frames"]) if etf_path.exists() else {}
        etf["NIFTYBEES.NS"] = prices.get("NIFTYBEES.NS", etf.get("NIFTYBEES.NS"))
        etf["LIQUIDBEES.NS"] = prices.get("LIQUIDBEES.NS", etf.get("LIQUIDBEES.NS"))
        _FALLBACK_CARD = {
            "500": fresh_account(prices["^NSEI"], etf, 500.0),
            "1000": fresh_account(prices["^NSEI"], etf, 1000.0),
        }
        return _FALLBACK_CARD
    except Exception as exc:
        return {"available": False, "error": exc.__class__.__name__}


def _mf_card(factory) -> dict | None:
    with factory() as session:
        row = session.scalar(select(MfDecision).order_by(MfDecision.session_date.desc(), MfDecision.id.desc()))
        if row is None:
            return None
        return {
            "strategy_id": row.strategy_id,
            "session": row.session_date.isoformat(),
            "asof": row.asof.isoformat(),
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
            "data_label": row.data_label,
        }


def _fund_card() -> dict | None:
    """Direct-plan units from the round-3 artifact, when that run has been written."""
    path = artifact_dir() / "strategy_gate_round3.json"
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    fresh = (payload.get("funds") or {}).get("fresh_holding_at_last_nav") or {}
    if not fresh.get("available"):
        return None
    return fresh


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.database_url)
    init_db(engine)
    factory = session_factory(engine)
    app = FastAPI(title="Setu", version=__version__)
    root = Path(__file__).resolve().parent
    app.mount("/static", StaticFiles(directory=root / "static"), name="static")
    templates = Jinja2Templates(directory=str(root / "templates"))
    app.state.settings = settings
    app.state.factory = factory

    @app.middleware("http")
    async def operator_guard(request: Request, call_next):
        path = request.url.path
        if _static_path(path):
            return await call_next(request)
        actor = _authenticate(request, settings)
        if actor is None:
            _audit(
                factory,
                settings,
                route=path,
                outcome=_denial_outcome(request, settings),
                actor="anonymous",
            )
            return JSONResponse(
                {"detail": "authentication required"},
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="Setu"'},
            )
        request.state.actor = actor
        request.state.csrf_token = _issue_csrf(request)
        if request.method in _UNSAFE_METHODS:
            body = await request.body()
            if not _csrf_ok(request, body):
                _audit(factory, settings, route=path, outcome="denied_csrf", actor=actor)
                response = JSONResponse({"detail": "csrf validation failed"}, status_code=403)
                if request.state.csrf_set_cookie:
                    _set_csrf_cookie(response, request)
                return response
        try:
            response = await call_next(request)
        except Exception:
            _audit(factory, settings, route=path, outcome="error", actor=actor)
            raise
        if request.state.csrf_set_cookie:
            _set_csrf_cookie(response, request)
        outcome = getattr(request.state, "audit_outcome", None)
        if not outcome:
            outcome = "view" if request.method == "GET" and response.status_code < 400 else (
                "completed" if response.status_code < 400 else "rejected"
            )
        _audit(factory, settings, route=path, outcome=outcome, actor=actor)
        return response

    def context(request: Request) -> dict:
        with factory() as session:
            signals = session.scalars(select(StrategySignal).order_by(StrategySignal.id.desc()).limit(80)).all()
            orders = session.scalars(select(Order).order_by(Order.id.desc()).limit(40)).all()
            positions = session.scalars(select(Position).where(Position.status == "open")).all()
            proposals = session.scalars(select(TradeProposal).order_by(TradeProposal.id.desc()).limit(40)).all()
            health = session.scalars(select(SystemHealth).order_by(SystemHealth.id.desc()).limit(12)).all()
            report = session.scalar(select(AuditLog).where(AuditLog.action == "daily_report").order_by(AuditLog.id.desc()))
            event_ids = [row.corporate_event_id for row in signals if row.corporate_event_id]
            filings = {}
            if event_ids:
                for event in session.scalars(select(CorporateEvent).where(CorporateEvent.id.in_(event_ids))).all():
                    filings[event.id] = event.source_url
            session.expunge_all()
            for row in signals:
                row.source_url = filings.get(row.corporate_event_id)
        return {
            "request": request,
            "kill": kill_switch_engaged(factory),
            "signals": signals,
            "orders": orders,
            "positions": positions,
            "proposals": proposals,
            "health": health,
            "report": None if report is None else report.detail,
            "version": __version__,
            "starting_equity": settings.starting_equity,
            "enabled_strategies": sorted(load_enabled_candidates()),
            "fallback": _fallback_card(),
            "fund_holding": _fund_card(),
            "mf": _mf_card(factory),
            "equity_book": latest_summary(),
            "paper_pilot": latest_pilot(),
            "active_book": "daily_cash_equity",
            "clock_phase": phase_for(now_ist()),
            "csrf_token": getattr(request.state, "csrf_token", ""),
            "registry": [
                {
                    "letter": spec.letter,
                    "name": spec.name,
                    "implemented": spec.implemented,
                    "paper_enabled": spec.paper_enabled,
                    "note": spec.note,
                }
                for spec in REGISTRY
            ],
        }

    @app.get("/health")
    def health():
        try:
            with factory() as session:
                session.scalar(select(SystemHealth.id).limit(1))
            db = "ok"
        except Exception as exc:
            return JSONResponse({"status": "error", "database": exc.__class__.__name__}, status_code=503)
        return {
            "status": "ok" if not kill_switch_engaged(factory) else "degraded",
            "database": db,
            "kill_switch": kill_switch_engaged(factory),
            "trading_mode": settings.trading_mode,
            "live_trading_enabled": settings.live_trading_enabled,
            "execution": "paper_simulated",
            "starting_equity": settings.starting_equity,
            "enabled_strategies": sorted(load_enabled_candidates()),
            "fallback": _fallback_card(),
            "mf_strategy": STRATEGY_ID,
            "mf_active": False,
            "active_book": "daily_cash_equity",
            "mf": _mf_card(factory),
            "config_issues": validate_settings(settings) + check_mf_capital(settings.starting_equity),
        }

    @app.get("/equity", response_class=HTMLResponse)
    def equity(request: Request):
        return templates.TemplateResponse(request, "equity.html", context(request))

    @app.get("/cycle", response_class=HTMLResponse)
    def cycle(request: Request):
        return templates.TemplateResponse(request, "cycle.html", context(request))

    @app.get("/", response_class=HTMLResponse)
    def overview(request: Request):
        return templates.TemplateResponse(request, "overview.html", context(request))

    @app.get("/scanner", response_class=HTMLResponse)
    def scanner(request: Request):
        return templates.TemplateResponse(request, "scanner.html", context(request))

    @app.get("/portfolio", response_class=HTMLResponse)
    def portfolio(request: Request):
        return templates.TemplateResponse(request, "portfolio.html", context(request))

    @app.get("/operations", response_class=HTMLResponse)
    def operations(request: Request):
        payload = context(request)
        with factory() as session:
            payload["risk_events"] = session.scalars(select(RiskEvent).order_by(RiskEvent.id.desc()).limit(30)).all()
            session.expunge_all()
        return templates.TemplateResponse(request, "operations.html", payload)

    @app.post("/kill-switch")
    def engage(request: Request, confirm: str = Form("")):
        if confirm != "stop":
            request.state.audit_outcome = "rejected_confirm"
            return RedirectResponse("/operations?error=confirm", status_code=303)
        broker = PaperBroker(factory, settings.trading_mode, settings.live_trading_enabled, settings.cost_schedule())
        trigger_kill_switch(factory, broker)
        request.state.audit_outcome = "engaged"
        return RedirectResponse("/operations", status_code=303)

    @app.post("/kill-switch/release")
    def release(request: Request, token: str = Form("")):
        try:
            release_kill_switch(factory, token, settings.operator_authorisation)
        except PermissionError:
            request.state.audit_outcome = "rejected_token"
            return RedirectResponse("/operations?error=token", status_code=303)
        request.state.audit_outcome = "released"
        return RedirectResponse("/operations", status_code=303)

    return app


def _set_csrf_cookie(response, request: Request) -> None:
    response.set_cookie(
        key=CSRF_COOKIE,
        value=request.state.csrf_token,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        path="/",
        max_age=12 * 60 * 60,
    )
