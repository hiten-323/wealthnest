"""Read-only Angel One SmartAPI market-data client.

Deliberately exposes only authentication, NSE market quotes, and historical
candles. No order, portfolio, position, or trading methods are implemented.
Credentials and session tokens must remain in process memory and must never
be logged or committed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Mapping, Sequence

import httpx

BASE_URL = "https://apiconnect.angelone.in"
LOGIN_PATH = "/rest/auth/angelbroking/user/v1/loginByPassword"
MARKET_DATA_PATH = "/rest/secure/angelbroking/market/v1/quote/"
CANDLE_PATH = "/rest/secure/angelbroking/historical/v1/getCandleData"
MAX_SYMBOLS_PER_QUOTE = 50


class AngelOneAPIError(RuntimeError):
    """Sanitised provider error; never includes credentials or response headers."""


@dataclass(frozen=True)
class AngelOneSession:
    jwt_token: str
    refresh_token: str
    feed_token: str


class AngelOneMarketDataClient:
    """Minimal SmartAPI client with no order-placement surface."""

    def __init__(
        self,
        *,
        api_key: str,
        client_local_ip: str,
        client_public_ip: str,
        mac_address: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        required = {
            "api_key": api_key,
            "client_local_ip": client_local_ip,
            "client_public_ip": client_public_ip,
            "mac_address": mac_address,
        }
        if any(not isinstance(v, str) or not v.strip() for v in required.values()):
            raise ValueError("Angel One API key and client network headers are required")
        self._api_key = api_key.strip()
        self._headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-ClientLocalIP": client_local_ip.strip(),
            "X-ClientPublicIP": client_public_ip.strip(),
            "X-MACAddress": mac_address.strip(),
            "X-PrivateKey": self._api_key,
        }
        self._http = http_client or httpx.Client(
            base_url=BASE_URL,
            timeout=httpx.Timeout(10.0, connect=5.0),
        )
        self._owns_http = http_client is None
        self._session: AngelOneSession | None = None

    @property
    def authenticated(self) -> bool:
        return self._session is not None

    def login(self, *, client_code: str, pin: str, totp: str) -> None:
        """Create a SmartAPI session. PIN and current TOTP are not retained."""
        if not all(isinstance(v, str) and v.strip() for v in (client_code, pin, totp)):
            raise ValueError("Client code, PIN, and current TOTP are required")
        response = self._request(
            "POST",
            LOGIN_PATH,
            json={"clientcode": client_code.strip(), "password": pin, "totp": totp},
            authenticated=False,
        )
        data = response.get("data") or {}
        tokens = (data.get("jwtToken"), data.get("refreshToken"), data.get("feedToken"))
        if not all(isinstance(token, str) and token for token in tokens):
            raise AngelOneAPIError("Angel One login response did not contain all session tokens")
        self._session = AngelOneSession(*tokens)
        self._client_code = client_code.strip()

    def market_quotes(
        self,
        *,
        exchange_tokens: Mapping[str, Sequence[str]],
        mode: Literal["LTP", "OHLC", "FULL"] = "FULL",
    ) -> dict[str, Any]:
        """Fetch at most 50 symbols per call; accepts NSE cash-market tokens only."""
        self._require_session()
        if mode not in {"LTP", "OHLC", "FULL"}:
            raise ValueError("Unsupported market-data mode")
        if set(exchange_tokens) != {"NSE"}:
            raise ValueError("Only NSE cash-equity/index tokens are allowed")
        tokens = list(exchange_tokens["NSE"])
        if not tokens or len(tokens) > MAX_SYMBOLS_PER_QUOTE:
            raise ValueError("Quote request must contain between 1 and 50 NSE tokens")
        if any(not isinstance(token, str) or not token.strip() for token in tokens):
            raise ValueError("Every symbol token must be a non-empty string")
        return self._request(
            "POST",
            MARKET_DATA_PATH,
            json={"mode": mode, "exchangeTokens": {"NSE": tokens}},
            authenticated=True,
        )

    def historical_candles(
        self,
        *,
        symbol_token: str,
        interval: str,
        from_datetime: str,
        to_datetime: str,
    ) -> dict[str, Any]:
        """Fetch NSE candle history. Date strings follow SmartAPI's documented format."""
        self._require_session()
        if not symbol_token.strip():
            raise ValueError("NSE symbol token is required")
        allowed_intervals = {
            "ONE_MINUTE", "THREE_MINUTE", "FIVE_MINUTE", "TEN_MINUTE",
            "FIFTEEN_MINUTE", "THIRTY_MINUTE", "ONE_HOUR", "ONE_DAY",
        }
        if interval not in allowed_intervals:
            raise ValueError("Unsupported candle interval")
        if not from_datetime.strip() or not to_datetime.strip():
            raise ValueError("Candle date range is required")
        return self._request(
            "POST",
            CANDLE_PATH,
            json={
                "exchange": "NSE",
                "symboltoken": symbol_token,
                "interval": interval,
                "fromdate": from_datetime,
                "todate": to_datetime,
            },
            authenticated=True,
        )

    def close(self) -> None:
        self._session = None
        if self._owns_http:
            self._http.close()

    def _require_session(self) -> None:
        if self._session is None:
            raise AngelOneAPIError("Angel One session is not authenticated")

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: Mapping[str, Any],
        authenticated: bool,
    ) -> dict[str, Any]:
        headers = dict(self._headers)
        if authenticated:
            self._require_session()
            assert self._session is not None
            headers["Authorization"] = f"Bearer {self._session.jwt_token}"
            headers["X-FeedToken"] = self._session.feed_token
            headers["X-ClientCode"] = self._client_code
        try:
            response = self._http.request(method, path, json=json, headers=headers)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise AngelOneAPIError("Angel One market-data request failed") from exc
        if not isinstance(payload, dict) or payload.get("status") is not True:
            raise AngelOneAPIError("Angel One returned an unsuccessful API response")
        return payload

    _client_code: str = ""

