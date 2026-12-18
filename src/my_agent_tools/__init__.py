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
    to_openai_schema,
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

__version__ = "0.1.0"


def create_default_registry() -> ToolRegistry:
    """Create a fresh ToolRegistry populated with all built-in tools."""
    return ToolRegistry(
        tools=[
            web_search_tool,
            read_page_tool,
        ]
    )


default_registry = create_default_registry()

__all__ = [
    "ReadPageInput",
    "ReadPageOutput",
    "Tool",
    "ToolError",
    "ToolExecutionError",
    "ToolNotFoundError",
    "ToolRegistry",
    "ToolValidationError",
    "WebSearchInput",
    "WebSearchOutput",
    "WebSearchResult",
    "__version__",
    "create_default_registry",
    "create_read_page_tool",
    "create_web_search_tool",
    "default_registry",
    "read_page",
    "read_page_tool",
    "to_anthropic_schema",
    "to_json_schema",
    "to_openai_schema",
    "web_search",
    "web_search_tool",
]
