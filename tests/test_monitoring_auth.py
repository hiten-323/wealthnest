"""Desk authentication, CSRF, and operator audit rows.

The release token and dashboard secrets below are test fixtures. They must not
appear in audit rows.
"""

import json

from fastapi.testclient import TestClient
from sqlalchemy import select

from setu.config import Settings
from setu.db.models import AuditLog, SystemHealth
from setu.db.session import make_engine, session_factory
from setu.execution.paper import kill_switch_engaged
from setu.monitoring.app import CSRF_COOKIE, create_app


_USER = "operator"
_PASSWORD = "desk-password-value"
_TOKEN = "dash-token-value"
_RELEASE = "RELEASE-TOKEN-do-not-log-9f3a"
_ACTOR = "desk-operator"

_PAGES = ("/", "/scanner", "/portfolio", "/operations", "/equity", "/cycle", "/health")


def _settings(tmp_path, **overrides) -> Settings:
    values = {
        "database_url": f"sqlite:///{tmp_path / 'auth.db'}",
        "trading_mode": "paper",
        "live_trading_enabled": False,
        "operator_authorisation": _RELEASE,
        "dashboard_username": _USER,
        "dashboard_password": _PASSWORD,
        "dashboard_token": _TOKEN,
        "dashboard_actor": _ACTOR,
    }
    values.update(overrides)
    return Settings(**values)


def _factory(settings: Settings):
    return session_factory(make_engine(settings.database_url))


def _audit_blob(settings: Settings) -> str:
    factory = _factory(settings)
    with factory() as session:
        rows = session.scalars(select(AuditLog)).all()
        health = session.scalars(select(SystemHealth)).all()
    parts = [
        json.dumps(
            {"action": row.action, "actor": row.actor, "detail": row.detail},
            default=str,
        )
        for row in rows
    ]
    parts.extend(row.detail or "" for row in health)
    return "\n".join(parts)


def _assert_secrets_absent(settings: Settings) -> None:
    blob = _audit_blob(settings)
    for secret in (_PASSWORD, _TOKEN, _RELEASE):
        assert secret not in blob


def _csrf(client: TestClient) -> str:
    token = client.cookies.get(CSRF_COOKIE)
    assert token
    return token


def test_unauthenticated_routes_are_rejected(tmp_path):
    settings = _settings(tmp_path)
    client = TestClient(create_app(settings))
    for path in _PAGES:
        response = client.get(path)
        assert response.status_code == 401, path
        assert response.json()["detail"] == "authentication required"
        assert "No signals yet" not in response.text
        assert "No paper orders" not in response.text
        assert "No risk events" not in response.text
        assert "No open paper positions" not in response.text
    for path in ("/openapi.json", "/docs"):
        assert client.get(path).status_code == 401
    stopped = client.post("/kill-switch", data={"confirm": "stop"})
    assert stopped.status_code == 401
    released = client.post("/kill-switch/release", data={"token": _RELEASE})
    assert released.status_code == 401
    assert kill_switch_engaged(_factory(settings)) is False
    _assert_secrets_absent(settings)
    factory = _factory(settings)
    with factory() as session:
        denied = session.scalars(
            select(AuditLog).where(AuditLog.action == "operator_action")
        ).all()
    assert denied
    assert any(row.detail["outcome"] == "denied_unauthenticated" and row.detail["route"] == "/kill-switch" for row in denied)
    assert all(row.actor == "anonymous" for row in denied)
    assert all(row.detail["timestamp"] for row in denied)


def test_invalid_credentials_are_rejected(tmp_path):
    settings = _settings(tmp_path)
    client = TestClient(create_app(settings))
    wrong_password = client.get("/operations", auth=(_USER, "not-the-password"))
    assert wrong_password.status_code == 401
    wrong_user = client.get("/portfolio", auth=("someone-else", _PASSWORD))
    assert wrong_user.status_code == 401
    wrong_token = client.get("/scanner", headers={"Authorization": "Bearer not-the-token"})
    assert wrong_token.status_code == 401
    assert "No signals yet" not in wrong_token.text
    assert kill_switch_engaged(_factory(settings)) is False
    factory = _factory(settings)
    with factory() as session:
        denied = session.scalars(select(AuditLog).where(AuditLog.action == "operator_action")).all()
    assert any(row.detail["outcome"] == "denied_credentials" for row in denied)
    assert "not-the-password" not in _audit_blob(settings)
    assert "not-the-token" not in _audit_blob(settings)
    _assert_secrets_absent(settings)


def test_partial_dashboard_config_fails_closed(tmp_path):
    partials = (
        {"dashboard_username": "operator", "dashboard_password": "", "dashboard_token": ""},
        {"dashboard_username": "", "dashboard_password": _PASSWORD, "dashboard_token": ""},
        {"dashboard_username": "", "dashboard_password": "", "dashboard_token": "   "},
    )
    for overrides in partials:
        settings = _settings(tmp_path, dashboard_actor="", **overrides)
        client = TestClient(create_app(settings))
        assert client.get("/health", auth=(_USER, _PASSWORD)).status_code == 401
        assert client.get("/health", headers={"Authorization": f"Bearer {_TOKEN}"}).status_code == 401
        assert kill_switch_engaged(_factory(settings)) is False


def test_unconfigured_dashboard_fails_closed(tmp_path):
    settings = _settings(
        tmp_path,
        dashboard_username="",
        dashboard_password="",
        dashboard_token="",
        dashboard_actor="",
    )
    client = TestClient(create_app(settings))
    guessed = client.post(
        "/kill-switch",
        data={"confirm": "stop"},
        auth=("setu", "setu"),
    )
    assert guessed.status_code == 401
    assert client.get("/health", headers={"Authorization": f"Bearer {_TOKEN}"}).status_code == 401
    assert client.get("/").status_code == 401
    assert kill_switch_engaged(_factory(settings)) is False
    factory = _factory(settings)
    with factory() as session:
        row = session.scalar(select(AuditLog).where(AuditLog.action == "operator_action"))
    assert row is not None
    assert row.detail["outcome"] == "denied_unconfigured"
    assert row.actor == "anonymous"
    assert "setu" not in json.dumps(row.detail)
    _assert_secrets_absent(settings)


def test_authenticated_reads_succeed_for_basic_and_bearer(tmp_path):
    settings = _settings(tmp_path)
    client = TestClient(create_app(settings))
    basic = client.get("/operations", auth=(_USER, _PASSWORD))
    assert basic.status_code == 200
    assert "Risk events" in basic.text
    assert "No risk events." in basic.text
    csrf = _csrf(client)
    assert csrf in basic.text
    assert _PASSWORD not in basic.text
    assert _TOKEN not in basic.text
    bearer = client.get("/scanner", headers={"Authorization": f"Bearer {_TOKEN}"})
    assert bearer.status_code == 200
    assert "No signals yet" in bearer.text
    portfolio = client.get("/portfolio", auth=(_USER, _PASSWORD))
    assert portfolio.status_code == 200
    assert "No paper orders." in portfolio.text
    overview = client.get("/", headers={"Authorization": f"Bearer {_TOKEN}"})
    assert overview.status_code == 200
    assert "No open paper positions." in overview.text
    health = client.get("/health", auth=(_USER, _PASSWORD))
    assert health.status_code == 200
    assert health.json()["execution"] == "paper_simulated"
    assert health.json()["live_trading_enabled"] is False
    static = client.get("/static/desk.css")
    assert static.status_code == 200
    _assert_secrets_absent(settings)


def test_invalid_csrf_is_rejected_and_logged_without_the_token(tmp_path):
    settings = _settings(tmp_path)
    client = TestClient(create_app(settings))
    auth = (_USER, _PASSWORD)
    assert client.get("/operations", auth=auth).status_code == 200
    missing = client.post("/kill-switch", data={"confirm": "stop"}, auth=auth)
    assert missing.status_code == 403
    assert missing.json()["detail"] == "csrf validation failed"
    mismatched = client.post(
        "/kill-switch/release",
        data={"token": _RELEASE, "csrf_token": "not-the-cookie-token"},
        auth=auth,
    )
    assert mismatched.status_code == 403
    header_mismatch = client.post(
        "/kill-switch",
        data={"confirm": "stop"},
        headers={"X-CSRF-Token": "still-not-the-cookie"},
        auth=auth,
    )
    assert header_mismatch.status_code == 403
    assert kill_switch_engaged(_factory(settings)) is False
    factory = _factory(settings)
    with factory() as session:
        denied = session.scalars(select(AuditLog).where(AuditLog.action == "operator_action")).all()
    csrf_rows = [row for row in denied if row.detail["outcome"] == "denied_csrf"]
    assert len(csrf_rows) >= 3
    assert {row.detail["route"] for row in csrf_rows} >= {"/kill-switch", "/kill-switch/release"}
    assert all(row.actor == _USER for row in csrf_rows)
    assert all(row.detail["timestamp"] for row in csrf_rows)
    _assert_secrets_absent(settings)


def test_operator_actions_succeed_and_are_audit_logged(tmp_path):
    settings = _settings(tmp_path)
    client = TestClient(create_app(settings))
    auth = (_USER, _PASSWORD)
    assert client.get("/operations", auth=auth).status_code == 200
    csrf = _csrf(client)
    rejected = client.post(
        "/kill-switch",
        data={"confirm": "nope", "csrf_token": csrf},
        auth=auth,
        follow_redirects=False,
    )
    assert rejected.status_code == 303
    assert kill_switch_engaged(_factory(settings)) is False
    stopped = client.post(
        "/kill-switch",
        data={"confirm": "stop"},
        headers={"X-CSRF-Token": csrf},
        auth=auth,
        follow_redirects=False,
    )
    assert stopped.status_code == 303
    assert kill_switch_engaged(_factory(settings)) is True
    bad_release = client.post(
        "/kill-switch/release",
        data={"token": "wrong-release-token", "csrf_token": csrf},
        auth=auth,
        follow_redirects=False,
    )
    assert bad_release.status_code == 303
    assert kill_switch_engaged(_factory(settings)) is True
    released = client.post(
        "/kill-switch/release",
        data={"token": _RELEASE, "csrf_token": csrf},
        headers={"Authorization": f"Bearer {_TOKEN}"},
        follow_redirects=False,
    )
    assert released.status_code == 303
    assert kill_switch_engaged(_factory(settings)) is False
    factory = _factory(settings)
    with factory() as session:
        rows = session.scalars(select(AuditLog).where(AuditLog.action == "operator_action")).all()
    by_outcome = {row.detail["outcome"]: row for row in rows}
    assert by_outcome["rejected_confirm"].detail["route"] == "/kill-switch"
    assert by_outcome["engaged"].detail["route"] == "/kill-switch"
    assert by_outcome["rejected_token"].detail["route"] == "/kill-switch/release"
    assert by_outcome["released"].detail["route"] == "/kill-switch/release"
    assert by_outcome["engaged"].actor == _USER
    assert by_outcome["released"].actor == _ACTOR
    for outcome in ("rejected_confirm", "engaged", "rejected_token", "released", "view"):
        row = by_outcome[outcome]
        assert row.detail["timestamp"]
        assert row.detail["actor"] == row.actor
        assert row.created_at is not None
    _assert_secrets_absent(settings)
