"""Alerts and broker dry-runs. No network and no secret in the result."""

import pytest

from setu.config import Settings
from setu.execution.brokers import UpstoxAdapter, ZerodhaKiteAdapter
from setu.execution.live_gate import LiveBrokerNotWired, LiveTradingDisabled
from setu.monitoring.alerts import Alert, AlertHook


def test_alerts_log_only_when_credentials_are_absent():
    hook = AlertHook()
    sent = hook.send(Alert("warning", "desk", "no trade"))
    assert hook.mode() == "log_only"
    assert sent["email"] == "unset"
    assert sent["telegram"] == "unset"
    assert sent["delivered"] is False
    assert "password" not in sent
    assert "token" not in sent


def test_alerts_use_the_injected_transport_and_not_a_network(monkeypatch):
    calls = []
    monkeypatch.setenv("SETU_ALERT_EMAIL", "desk@example.com")
    monkeypatch.setenv("SETU_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SETU_SMTP_PASSWORD", "secret-value")
    monkeypatch.setenv("SETU_TELEGRAM_BOT_TOKEN", "token-value")
    monkeypatch.setenv("SETU_TELEGRAM_CHAT_ID", "100")
    hook = AlertHook.from_env()
    hook.email_transport = lambda *args: calls.append(("email", args[4], args[5]))
    hook.telegram_transport = lambda *args: calls.append(("telegram", args[1]))
    sent = hook.send(Alert("info", "session", "settled"))
    assert sent["email"] == "sent"
    assert sent["telegram"] == "sent"
    assert sent["delivered"] is True
    assert calls[0] == ("email", "desk@example.com", "session")
    assert calls[1][0] == "telegram"
    assert "secret-value" not in str(sent)
    assert "token-value" not in str(sent)


def test_dry_run_brokers_build_a_cash_order_and_refuse_a_live_post():
    zerodha = ZerodhaKiteAdapter()
    preview = zerodha.preview_order(symbol="reliance", exchange="nse", side="buy", quantity=1)
    assert preview["dry_run"] is True
    assert preview["live_order_sent"] is False
    assert preview["key_present"] is False
    assert preview["payload"]["product"] == "CNC"
    assert preview["payload"]["tradingsymbol"] == "RELIANCE"
    upstox = UpstoxAdapter.from_env()
    other = upstox.preview_order(symbol="TCS", exchange="BSE", side="SELL", quantity=2)
    assert other["payload"]["product"] == "D"
    assert other["payload"]["instrument_token"] is None
    paper = Settings(trading_mode="paper", live_trading_enabled=False, operator_authorisation="")
    with pytest.raises(LiveTradingDisabled):
        zerodha.place_order(paper, symbol="RELIANCE", quantity=1)
    opened = Settings(
        trading_mode="live",
        live_trading_enabled=True,
        compliance_checklist_complete=True,
        operator_authorisation="owner-approved",
    )
    with pytest.raises(LiveBrokerNotWired):
        upstox.place_order(opened, symbol="TCS", quantity=1)
