"""Built-in tool collections."""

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
