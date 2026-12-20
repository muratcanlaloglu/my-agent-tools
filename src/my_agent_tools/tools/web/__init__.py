"""Web tools: `web_search`, `search_news`, `search_videos`, and `read_page`."""

from my_agent_tools.tools.web.models import (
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
)
from my_agent_tools.tools.web.news import (
    create_search_news_tool,
    search_news,
    search_news_tool,
)
from my_agent_tools.tools.web.read_page import (
    create_read_page_tool,
    read_page,
    read_page_tool,
)
from my_agent_tools.tools.web.search import (
    create_web_search_tool,
    web_search,
    web_search_tool,
)
from my_agent_tools.tools.web.videos import (
    create_search_videos_tool,
    search_videos,
    search_videos_tool,
)

__all__ = [
    "NewsSearchResult",
    "ReadPageInput",
    "ReadPageOutput",
    "SearchNewsInput",
    "SearchNewsOutput",
    "SearchVideosInput",
    "SearchVideosOutput",
    "VideoSearchResult",
    "WebSearchInput",
    "WebSearchOutput",
    "WebSearchResult",
    "create_read_page_tool",
    "create_search_news_tool",
    "create_search_videos_tool",
    "create_web_search_tool",
    "read_page",
    "read_page_tool",
    "search_news",
    "search_news_tool",
    "search_videos",
    "search_videos_tool",
    "web_search",
    "web_search_tool",
]
