"""Built-in tool collections."""

from my_agent_tools.tools.weather import (
    GetWeatherInput,
    GetWeatherOutput,
    WeatherForecastDay,
    create_get_weather_tool,
    get_weather,
    get_weather_tool,
)
from my_agent_tools.tools.web import (
    ReadPageInput,
    ReadPageOutput,
    WebSearchInput,
    WebSearchOutput,
    WebSearchResult,
    create_read_page_tool,
    create_web_search_tool,
    read_page,
    read_page_tool,
    web_search,
    web_search_tool,
)

__all__ = [
    "GetWeatherInput",
    "GetWeatherOutput",
    "ReadPageInput",
    "ReadPageOutput",
    "WeatherForecastDay",
    "WebSearchInput",
    "WebSearchOutput",
    "WebSearchResult",
    "create_get_weather_tool",
    "create_read_page_tool",
    "create_web_search_tool",
    "get_weather",
    "get_weather_tool",
    "read_page",
    "read_page_tool",
    "web_search",
    "web_search_tool",
]
