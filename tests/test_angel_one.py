from typing import Any

import httpx
import pytest

from setu.data.angel_one import AngelOneAPIError, AngelOneMarketDataClient


def make_client(handler):
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport, base_url="https://apiconnect.angelone.in")
    return AngelOneMarketDataClient(
        api_key="test-api-key",
        client_local_ip="127.0.0.1",
        client_public_ip="203.0.113.10",
        mac_address="00:11:22:33:44:55",
        http_client=http,
    )


def test_login_and_nse_quote_only():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request):
        seen.append(request)
        if request.url.path.endswith("loginByPassword"):
            return httpx.Response(200, json={"status": True, "data": {
                "jwtToken": "jwt", "refreshToken": "refresh", "feedToken": "feed"
            }})
        return httpx.Response(200, json={"status": True, "data": {"fetched": {}}})

    client = make_client(handler)
    client.login(client_code="CLIENT1", pin="1234", totp="654321")
    result = client.market_quotes(exchange_tokens={"NSE": ["99926000", "3045"]})
    assert result["status"] is True
    assert seen[1].headers["Authorization"] == "Bearer jwt"
    assert seen[1].headers["X-FeedToken"] == "feed"
    assert seen[1].json()["exchangeTokens"] == {"NSE": ["99926000", "3045"]}


def test_quotes_require_login():
    client = make_client(lambda request: httpx.Response(200, json={"status": True}))
    with pytest.raises(AngelOneAPIError, match="not authenticated"):
        client.market_quotes(exchange_tokens={"NSE": ["3045"]})


@pytest.mark.parametrize("exchange_tokens", [
    {"NFO": ["123"]},
    {"NSE": []},
    {"NSE": [str(i) for i in range(51)]},
])
def test_quote_scope_and_batch_size_are_restricted(exchange_tokens):
    client = make_client(lambda request: httpx.Response(200, json={"status": True}))
    client.login = lambda **kwargs: None
    client._session = object()  # type: ignore[assignment]
    with pytest.raises(ValueError):
        client.market_quotes(exchange_tokens=exchange_tokens)


def test_candle_interval_is_allowlisted():
    client = make_client(lambda request: httpx.Response(200, json={"status": True}))
    client._session = object()  # type: ignore[assignment]
    with pytest.raises(ValueError, match="interval"):
        client.historical_candles(
            symbol_token="3045", interval="ONE_TICK",
            from_datetime="2026-12-10 09:15", to_datetime="2026-12-10 15:30",
        )


def test_failed_api_response_is_sanitised():
    def handler(request: httpx.Request):
        if request.url.path.endswith("loginByPassword"):
            return httpx.Response(200, json={"status": True, "data": {
                "jwtToken": "jwt", "refreshToken": "refresh", "feedToken": "feed"
            }})
        return httpx.Response(200, json={"status": False, "message": "private provider detail"})

    client = make_client(handler)
    client.login(client_code="CLIENT1", pin="1234", totp="654321")
    with pytest.raises(AngelOneAPIError, match="unsuccessful"):
        client.market_quotes(exchange_tokens={"NSE": ["3045"]})
