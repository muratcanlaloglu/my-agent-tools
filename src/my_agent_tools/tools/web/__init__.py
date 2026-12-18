"""Web tools: `web_search` (ddgs) and `read_page` (httpx + trafilatura)."""

from my_agent_tools.tools.web.models import (
    ReadPageInput,
    ReadPageOutput,
    WebSearchInput,
    WebSearchOutput,
    WebSearchResult,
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

__all__ = [
    "ReadPageInput",
    "ReadPageOutput",
    "WebSearchInput",
    "WebSearchOutput",
    "WebSearchResult",
    "create_read_page_tool",
    "create_web_search_tool",
    "read_page",
    "read_page_tool",
    "web_search",
    "web_search_tool",
]
