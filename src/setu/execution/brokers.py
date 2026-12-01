"""Broker adapters in dry-run. No key is required, and no live order is posted.

Zerodha's Kite Connect and Upstox both need an access token before a session
exists. This module builds the order body and stops. A live post is refused
until the owner approval gates are open, and even then this build does not
call the broker.
"""

from __future__ import annotations

import os

from setu.execution.live_gate import LiveBrokerNotWired, assert_live_order_path


class _DryRunBroker:
    name = "dry_run"
    product = "CNC"

    def __init__(self, api_key: str = "", access_token: str = "") -> None:
        self.api_key = api_key.strip()
        self.access_token = access_token.strip()

    def key_present(self) -> bool:
        return bool(self.api_key and self.access_token)

    def preview_order(
        self,
        *,
        symbol: str,
        exchange: str,
        side: str,
        quantity: int,
        order_type: str = "MARKET",
    ) -> dict:
        if quantity < 1:
            raise ValueError("quantity")
        if side.upper() not in {"BUY", "SELL"}:
            raise ValueError("side")
        if exchange.upper() not in {"NSE", "BSE"}:
            raise ValueError("exchange")
        return {
            "broker": self.name,
            "dry_run": True,
            "live_order_sent": False,
            "key_present": self.key_present(),
            "product": self.product,
            "leverage": False,
            "payload": self._payload(symbol=symbol, exchange=exchange, side=side, quantity=quantity, order_type=order_type),
        }

    def place_order(self, settings, **kwargs) -> None:
        assert_live_order_path(
            settings.trading_mode,
            settings.live_trading_enabled,
            settings.compliance_checklist_complete,
            settings.operator_authorisation,
        )
        raise LiveBrokerNotWired(
            f"{self.name} refused the live post. Owner approval opened the gate and this build still does not call the broker."
        )

    def _payload(self, **kwargs) -> dict:
        raise NotImplementedError


class ZerodhaKiteAdapter(_DryRunBroker):
    name = "zerodha_kite"
    product = "CNC"

    @classmethod
    def from_env(cls) -> "ZerodhaKiteAdapter":
        return cls(os.environ.get("ZERODHA_API_KEY", ""), os.environ.get("ZERODHA_ACCESS_TOKEN", ""))

    def _payload(self, **kwargs) -> dict:
        return {
            "exchange": kwargs["exchange"].upper(),
            "tradingsymbol": kwargs["symbol"].upper(),
            "transaction_type": kwargs["side"].upper(),
            "quantity": int(kwargs["quantity"]),
            "product": "CNC",
            "order_type": kwargs["order_type"].upper(),
            "validity": "DAY",
        }


class UpstoxAdapter(_DryRunBroker):
    name = "upstox"
    product = "D"

    @classmethod
    def from_env(cls) -> "UpstoxAdapter":
        return cls("", os.environ.get("UPSTOX_ACCESS_TOKEN", ""))

    def key_present(self) -> bool:
        return bool(self.access_token)

    def _payload(self, **kwargs) -> dict:
        return {
            "quantity": int(kwargs["quantity"]),
            "product": "D",
            "validity": "DAY",
            "price": 0,
            "tag": "setu-dry-run",
            "instrument_token": None,
            "trading_symbol": kwargs["symbol"].upper(),
            "exchange": kwargs["exchange"].upper(),
            "transaction_type": kwargs["side"].upper(),
            "order_type": kwargs["order_type"].upper(),
            "note": "instrument_token is not looked up without an Upstox session",
        }
