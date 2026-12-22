"""Unit tests for `convert_currency` tool."""

from __future__ import annotations

import json

import httpx
import pytest

from my_agent_tools import (
    ToolExecutionError,
    ToolValidationError,
    convert_currency,
    convert_currency_tool,
    create_convert_currency_tool,
)


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_convert_currency_calculates_amount_and_formats() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "amount": 1.0,
                "base": "USD",
                "date": "2026-12-22",
                "rates": {"TRY": 35.5},
            },
            request=request,
        )

    with _mock_client(handler) as client:
        output = convert_currency(100, "usd", "try", client=client)

    assert len(captured) == 1
    assert captured[0].url.params["base"] == "USD"
    assert captured[0].url.params["symbols"] == "TRY"
    assert output.from_currency == "USD"
    assert output.to_currency == "TRY"
    assert output.rate == 35.5
    assert output.converted_amount == 3550.0
    assert output.date == "2026-12-22"
    assert "100 USD = 3,550.00 TRY" in output.to_markdown()


def test_convert_currency_same_currency_short_circuits() -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500, request=request)

    with _mock_client(handler) as client:
        tool = create_convert_currency_tool(client=client)
        result = json.loads(
            tool.run_json({"amount": 42.5, "from_currency": "eur", "to_currency": "EUR"})
        )

    assert called is False
    assert result["rate"] == 1.0
    assert result["converted_amount"] == 42.5


def test_convert_currency_validation_and_errors() -> None:
    with pytest.raises(ToolValidationError):
        convert_currency_tool.run({"amount": -10, "from_currency": "USD", "to_currency": "EUR"})

    with pytest.raises(ToolValidationError):
        convert_currency_tool.run({"amount": 10, "from_currency": "US", "to_currency": "EUR"})

    def error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="Not Found", request=request)

    with (
        _mock_client(error_handler) as client,
        pytest.raises(ToolExecutionError, match="HTTP 404"),
    ):
        convert_currency(10, "USD", "XYZ", client=client)
