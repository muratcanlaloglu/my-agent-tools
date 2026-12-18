"""Unit tests for the `get_weather` tool."""

from __future__ import annotations

import json

import httpx
import pytest

from my_agent_tools import (
    ToolExecutionError,
    ToolValidationError,
    create_get_weather_tool,
    get_weather,
    get_weather_tool,
)


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


SAMPLE_WTTR_RESPONSE = {
    "current_condition": [
        {
            "temp_C": "18",
            "FeelsLikeC": "17",
            "humidity": "65",
            "windspeedKmph": "15",
            "winddir16Point": "NE",
            "uvIndex": "4",
            "visibility": "10",
            "observation_time": "10:30 AM",
            "weatherDesc": [{"value": "Partly cloudy"}],
        }
    ],
    "nearest_area": [
        {
            "areaName": [{"value": "Istanbul"}],
            "country": [{"value": "Turkey"}],
        }
    ],
    "weather": [
        {"date": "2026-12-19", "mintempC": "12", "maxtempC": "19"},
        {"date": "2026-12-20", "mintempC": "10", "maxtempC": "16"},
    ],
}


def test_get_weather_parses_wttr_response() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=SAMPLE_WTTR_RESPONSE, request=request)

    with _mock_client(handler) as client:
        output = get_weather("  Istanbul  ", client=client)

    assert len(captured) == 1
    assert captured[0].url.path == "/Istanbul"
    assert captured[0].url.params["format"] == "j1"

    assert output.city == "Istanbul"
    assert output.country == "Turkey"
    assert output.condition == "Partly cloudy"
    assert output.temp_c == 18
    assert output.feels_like_c == 17
    assert output.humidity == 65
    assert output.wind_kmph == 15
    assert output.wind_dir == "NE"
    assert output.uv_index == 4
    assert output.visibility_km == 10
    assert len(output.forecast) == 2
    assert output.forecast[0].date == "2026-12-19"

    md = output.to_markdown()
    assert "Weather in Istanbul, Turkey: Partly cloudy, 18°C" in md
    assert "Feels like 17°C" in md
    assert "2026-12-19: 12°C - 19°C" in md


def test_get_weather_url_encodes_city_and_tool_schema_only_has_city() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=SAMPLE_WTTR_RESPONSE, request=request)

    schema = get_weather_tool.to_json_schema()
    assert list(schema["properties"].keys()) == ["city"]
    assert schema["required"] == ["city"]

    with _mock_client(handler) as client:
        tool = create_get_weather_tool(client=client)
        result_json = tool.run_json('{"city": "New York"}')

    assert captured[0].url.raw_path.startswith(b"/New%20York")
    parsed = json.loads(result_json)
    assert parsed["temp_c"] == 18


def test_get_weather_handles_errors() -> None:
    def http_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service Unavailable", request=request)

    def bad_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="Unknown location", request=request)

    def missing_data(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"current_condition": []}, request=request)

    with (
        _mock_client(http_error) as client,
        pytest.raises(ToolExecutionError, match="HTTP 503"),
    ):
        get_weather("Istanbul", client=client)

    with (
        _mock_client(bad_json) as client,
        pytest.raises(ToolExecutionError, match="Invalid JSON"),
    ):
        get_weather("Nowhere", client=client)

    with (
        _mock_client(missing_data) as client,
        pytest.raises(ToolExecutionError, match="not available"),
    ):
        get_weather("Nowhere", client=client)


def test_get_weather_rejects_blank_city() -> None:
    with pytest.raises(ToolValidationError):
        get_weather_tool.run({"city": "   "})
