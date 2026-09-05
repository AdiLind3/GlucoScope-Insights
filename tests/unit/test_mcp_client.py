# -*- coding: utf-8 -*-
"""TDD tests for the GlucoVision MCP server's HTTP client — all HTTP calls mocked."""
import httpx
import pytest

from mcp_server.client import GlucoVisionApiError, api_request


def _client_with_transport(monkeypatch: pytest.MonkeyPatch, transport: httpx.MockTransport) -> None:
    class _PatchedAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs) -> None:
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr("mcp_server.client.httpx.AsyncClient", _PatchedAsyncClient)


class TestApiRequestSuccess:
    async def test_returns_decoded_json_body(self, monkeypatch: pytest.MonkeyPatch) -> None:
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"glucose_mg_dl": 118.0}))
        _client_with_transport(monkeypatch, transport)

        result = await api_request("GET", "/api/v1/glucose/current")

        assert result == {"glucose_mg_dl": 118.0}

    async def test_forwards_query_params_to_the_request_url(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, str] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["query"] = str(request.url.params)
            return httpx.Response(200, json=[])

        _client_with_transport(monkeypatch, httpx.MockTransport(handler))

        await api_request("GET", "/api/v1/glucose/history", params={"hours": 6})

        assert captured["query"] == "hours=6"


class TestApiRequestConnectionFailures:
    async def test_connect_error_raises_glucovision_api_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        _client_with_transport(monkeypatch, httpx.MockTransport(handler))

        with pytest.raises(GlucoVisionApiError):
            await api_request("GET", "/api/v1/glucose/current")

    async def test_connect_error_message_suggests_starting_the_backend(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        _client_with_transport(monkeypatch, httpx.MockTransport(handler))

        with pytest.raises(GlucoVisionApiError, match="uvicorn"):
            await api_request("GET", "/api/v1/glucose/current")

    async def test_timeout_raises_glucovision_api_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.TimeoutException("timed out", request=request)

        _client_with_transport(monkeypatch, httpx.MockTransport(handler))

        with pytest.raises(GlucoVisionApiError):
            await api_request("GET", "/api/v1/glucose/current")


class TestApiRequestHttpStatusErrors:
    async def test_404_raises_glucovision_api_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        transport = httpx.MockTransport(lambda request: httpx.Response(404, json={"detail": "no data"}))
        _client_with_transport(monkeypatch, transport)

        with pytest.raises(GlucoVisionApiError, match="no data"):
            await api_request("GET", "/api/v1/glucose/day/2026-01-01")

    async def test_422_raises_glucovision_api_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        transport = httpx.MockTransport(lambda request: httpx.Response(422, json={"detail": "bad days"}))
        _client_with_transport(monkeypatch, transport)

        with pytest.raises(GlucoVisionApiError, match="bad days"):
            await api_request("GET", "/api/v1/metrics/summary")

    async def test_429_raises_glucovision_api_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        transport = httpx.MockTransport(lambda request: httpx.Response(429, json={"detail": "slow down"}))
        _client_with_transport(monkeypatch, transport)

        with pytest.raises(GlucoVisionApiError, match="Rate limit"):
            await api_request("GET", "/api/v1/glucose/current")

    async def test_503_raises_glucovision_api_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        transport = httpx.MockTransport(lambda request: httpx.Response(503, json={"detail": "not trained"}))
        _client_with_transport(monkeypatch, transport)

        with pytest.raises(GlucoVisionApiError, match="not trained"):
            await api_request("GET", "/api/v1/predictions/next-hour")

    async def test_generic_5xx_raises_glucovision_api_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        transport = httpx.MockTransport(lambda request: httpx.Response(500, text="boom"))
        _client_with_transport(monkeypatch, transport)

        with pytest.raises(GlucoVisionApiError, match="500"):
            await api_request("GET", "/api/v1/glucose/current")
