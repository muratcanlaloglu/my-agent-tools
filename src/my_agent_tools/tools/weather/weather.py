"""Weather tool powered by `wttr.in`."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.weather.models import (
    GetWeatherInput,
    GetWeatherOutput,
    WeatherForecastDay,
)

GET_WEATHER_DESCRIPTION = (
    "Get the current weather and short forecast for a given city using wttr.in."
)

WTTR_BASE_URL = "https://wttr.in"
DEFAULT_TIMEOUT = 10.0


def get_weather(
    city: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    client: httpx.Client | None = None,
) -> GetWeatherOutput:
    """Fetch current weather and forecast for `city` from wttr.in."""
    params = GetWeatherInput(city=city)
    return _execute_get_weather(params, timeout=timeout, client=client)


def _execute_get_weather(
    params: GetWeatherInput,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    client: httpx.Client | None = None,
) -> GetWeatherOutput:
    encoded_city = quote(params.city, safe="")
    url = f"{WTTR_BASE_URL}/{encoded_city}"
    headers = {
        "User-Agent": "my-agent-tools/0.1",
        "Accept": "application/json",
    }

    owns_client = client is None
    http_client = client or httpx.Client(follow_redirects=True, timeout=timeout)
    try:
        response = http_client.get(url, params={"format": "j1"}, headers=headers)
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPStatusError as exc:
        raise ToolExecutionError(
            f"HTTP {exc.response.status_code} while fetching weather for {params.city!r}.",
            tool_name="get_weather",
        ) from exc
    except httpx.HTTPError as exc:
        raise ToolExecutionError(
            f"Request error while fetching weather for {params.city!r}: {exc}",
            tool_name="get_weather",
        ) from exc
    except ValueError as exc:
        raise ToolExecutionError(
            f"Invalid JSON response from wttr.in for {params.city!r}.",
            tool_name="get_weather",
        ) from exc
    finally:
        if owns_client:
            http_client.close()

    return _parse_wttr_response(payload, fallback_city=params.city)


def _parse_wttr_response(payload: Any, *, fallback_city: str) -> GetWeatherOutput:
    if not isinstance(payload, dict):
        raise ToolExecutionError(
            f"Unexpected response format from wttr.in for {fallback_city!r}.",
            tool_name="get_weather",
        )

    conditions = payload.get("current_condition")
    if not isinstance(conditions, list) or not conditions or not isinstance(conditions[0], dict):
        raise ToolExecutionError(
            f"Weather data not available for {fallback_city!r}.",
            tool_name="get_weather",
        )
    current = conditions[0]

    temp_c = _to_int(current.get("temp_C"))
    if temp_c is None:
        raise ToolExecutionError(
            f"Missing temperature in wttr.in response for {fallback_city!r}.",
            tool_name="get_weather",
        )

    area = _first_dict(payload.get("nearest_area"))
    resolved_city = _first_value(area.get("areaName")) or fallback_city
    country = _first_value(area.get("country"))
    condition = _first_value(current.get("weatherDesc")) or "Unknown"

    feels_like = _to_int(current.get("FeelsLikeC") or current.get("feelsLikeC"))
    forecast: list[WeatherForecastDay] = []
    for day in payload.get("weather") or []:
        if not isinstance(day, dict) or not day.get("date"):
            continue
        forecast.append(
            WeatherForecastDay(
                date=str(day["date"]),
                min_temp_c=_to_int(day.get("mintempC")),
                max_temp_c=_to_int(day.get("maxtempC")),
            )
        )

    return GetWeatherOutput(
        city=resolved_city,
        country=country,
        condition=condition,
        temp_c=temp_c,
        feels_like_c=feels_like,
        humidity=_to_int(current.get("humidity")),
        wind_kmph=_to_int(current.get("windspeedKmph")),
        wind_dir=_clean_str(current.get("winddir16Point")),
        uv_index=_to_int(current.get("uvIndex")),
        visibility_km=_to_int(current.get("visibility")),
        observation_time=_clean_str(current.get("observation_time")),
        forecast=forecast,
    )


def _first_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return value[0]
    return {}


def _first_value(value: Any) -> str | None:
    item = _first_dict(value)
    return _clean_str(item.get("value"))


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _to_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(round(float(str(value).strip())))
    except (ValueError, TypeError):
        return None


def create_get_weather_tool(
    *,
    timeout: float = DEFAULT_TIMEOUT,
    client: httpx.Client | None = None,
) -> Tool[GetWeatherInput, GetWeatherOutput]:
    """Create a configured `get_weather` Tool instance."""

    def _handler(params: GetWeatherInput) -> GetWeatherOutput:
        return _execute_get_weather(params, timeout=timeout, client=client)

    return Tool(
        name="get_weather",
        description=GET_WEATHER_DESCRIPTION,
        input_model=GetWeatherInput,
        output_model=GetWeatherOutput,
        handler=_handler,
        tags=("weather",),
    )


get_weather_tool = create_get_weather_tool()
