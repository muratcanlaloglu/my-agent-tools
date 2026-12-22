"""Web tools: search, news, videos, page reader, RSS feeds, and HTTP requests."""

from my_agent_tools.tools.web.http_request import (
    create_http_request_tool,
    http_request,
    http_request_tool,
)
from my_agent_tools.tools.web.models import (
    FetchRssInput,
    FetchRssOutput,
    HttpRequestInput,
    HttpRequestOutput,
    NewsSearchResult,
    ReadPageInput,
    ReadPageOutput,
    RssItem,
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
from my_agent_tools.tools.web.rss import (
    create_fetch_rss_tool,
    fetch_rss,
    fetch_rss_tool,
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
    "FetchRssInput",
    "FetchRssOutput",
    "HttpRequestInput",
    "HttpRequestOutput",
    "NewsSearchResult",
    "ReadPageInput",
    "ReadPageOutput",
    "RssItem",
    "SearchNewsInput",
    "SearchNewsOutput",
    "SearchVideosInput",
    "SearchVideosOutput",
    "VideoSearchResult",
    "WebSearchInput",
    "WebSearchOutput",
    "WebSearchResult",
    "create_fetch_rss_tool",
    "create_http_request_tool",
    "create_read_page_tool",
    "create_search_news_tool",
    "create_search_videos_tool",
    "create_web_search_tool",
    "fetch_rss",
    "fetch_rss_tool",
    "http_request",
    "http_request_tool",
    "read_page",
    "read_page_tool",
    "search_news",
    "search_news_tool",
    "search_videos",
    "search_videos_tool",
    "web_search",
    "web_search_tool",
]
