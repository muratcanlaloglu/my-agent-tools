"""My personal tools for AI agents."""

from my_agent_tools.core import (
    Tool,
    ToolError,
    ToolExecutionError,
    ToolNotFoundError,
    ToolRegistry,
    ToolValidationError,
    to_anthropic_schema,
    to_json_schema,
    to_openai_responses_schema,
    to_openai_schema,
)
from my_agent_tools.tools.utility import (
    CalculateInput,
    CalculateOutput,
    GetCurrentTimeInput,
    GetCurrentTimeOutput,
    calculate,
    calculate_tool,
    create_calculate_tool,
    create_get_current_time_tool,
    get_current_time,
    get_current_time_tool,
)
from my_agent_tools.tools.weather import (
    GetWeatherInput,
    GetWeatherOutput,
    WeatherForecastDay,
    create_get_weather_tool,
    get_weather,
    get_weather_tool,
)
from my_agent_tools.tools.web import (
    NewsSearchResult,
    ReadPageInput,
    ReadPageOutput,
    SearchNewsInput,
    SearchNewsOutput,
    SearchVideosInput,
    SearchVideosOutput,
    VideoSearchResult,
    WebSearchInput,
    WebSearchOutput,
    WebSearchResult,
    create_read_page_tool,
    create_search_news_tool,
    create_search_videos_tool,
    create_web_search_tool,
    read_page,
    read_page_tool,
    search_news,
    search_news_tool,
    search_videos,
    search_videos_tool,
    web_search,
    web_search_tool,
)

__version__ = "0.1.0"


def create_default_registry() -> ToolRegistry:
    """Create a fresh ToolRegistry populated with all built-in tools."""
    return ToolRegistry(
        tools=[
            web_search_tool,
            search_news_tool,
            search_videos_tool,
            read_page_tool,
            get_weather_tool,
            get_current_time_tool,
            calculate_tool,
        ]
    )


default_registry = create_default_registry()

__all__ = [
    "CalculateInput",
    "CalculateOutput",
    "GetCurrentTimeInput",
    "GetCurrentTimeOutput",
    "GetWeatherInput",
    "GetWeatherOutput",
    "NewsSearchResult",
    "ReadPageInput",
    "ReadPageOutput",
    "SearchNewsInput",
    "SearchNewsOutput",
    "SearchVideosInput",
    "SearchVideosOutput",
    "Tool",
    "ToolError",
    "ToolExecutionError",
    "ToolNotFoundError",
    "ToolRegistry",
    "ToolValidationError",
    "VideoSearchResult",
    "WeatherForecastDay",
    "WebSearchInput",
    "WebSearchOutput",
    "WebSearchResult",
    "__version__",
    "calculate",
    "calculate_tool",
    "create_calculate_tool",
    "create_default_registry",
    "create_get_current_time_tool",
    "create_get_weather_tool",
    "create_read_page_tool",
    "create_search_news_tool",
    "create_search_videos_tool",
    "create_web_search_tool",
    "default_registry",
    "get_current_time",
    "get_current_time_tool",
    "get_weather",
    "get_weather_tool",
    "read_page",
    "read_page_tool",
    "search_news",
    "search_news_tool",
    "search_videos",
    "search_videos_tool",
    "to_anthropic_schema",
    "to_json_schema",
    "to_openai_responses_schema",
    "to_openai_schema",
    "web_search",
    "web_search_tool",
]
