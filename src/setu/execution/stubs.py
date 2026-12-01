from __future__ import annotations

from setu.execution.live_gate import assert_live_order_path


class _UnwiredBroker:
    """Adapter shell for a broker that is intentionally not connected."""

    name = "unwired"

    def __init__(self, settings) -> None:
        self.settings = settings

    def place_order(self, **_kwargs):
        assert_live_order_path(
            self.settings.trading_mode,
            self.settings.live_trading_enabled,
            self.settings.compliance_checklist_complete,
            self.settings.operator_authorisation,
        )


class KiteConnectStub(_UnwiredBroker):
    name = "zerodha_kite"


class UpstoxStub(_UnwiredBroker):
    name = "upstox"


class AngelSmartApiStub(_UnwiredBroker):
    name = "angel_smartapi"


class DhanStub(_UnwiredBroker):
    name = "dhan"
