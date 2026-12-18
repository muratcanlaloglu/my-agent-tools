"""Web search tool powered by `ddgs` (Dux Distributed Global Search)."""

from __future__ import annotations

from typing import Any, Literal

from ddgs import DDGS
from ddgs.exceptions import DDGSException

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.web.models import (
    WebSearchInput,
    WebSearchOutput,
    WebSearchResult,
)

WEB_SEARCH_DESCRIPTION = (
    "Search the web for up-to-date information, documentation, articles, and URLs. "
    "Returns titles, URLs, and short snippets. Use `read_page` to inspect a specific URL in full."
)


def web_search(
    query: str,
    *,
    max_results: int = 5,
    region: str = "us-en",
    safesearch: Literal["on", "moderate", "off"] = "moderate",
    timelimit: Literal["d", "w", "m", "y"] | None = None,
    backend: str = "auto",
    timeout: int = 10,
    proxy: str | None = None,
    verify: bool | str = True,
) -> WebSearchOutput:
    """Search the web using `ddgs` and return structured results."""
    params = WebSearchInput(
        query=query,
        max_results=max_results,
        region=region,
        safesearch=safesearch,
        timelimit=timelimit,
        backend=backend,
    )
    return _execute_web_search(
        params,
        timeout=timeout,
        proxy=proxy,
        verify=verify,
    )


def _execute_web_search(
    params: WebSearchInput,
    *,
    timeout: int = 10,
    proxy: str | None = None,
    verify: bool | str = True,
) -> WebSearchOutput:
    client = DDGS(proxy=proxy, timeout=timeout, verify=verify)
    raw_results = _query_ddgs(client, params)
    results = _parse_results(raw_results)

    return WebSearchOutput(
        query=params.query,
        results=results,
        total_results=len(results),
    )


def _query_ddgs(client: DDGS, params: WebSearchInput) -> list[dict[str, Any]]:
    try:
        return (
            client.text(
                query=params.query,
                region=params.region,
                safesearch=params.safesearch,
                timelimit=params.timelimit,
                max_results=params.max_results,
                backend=params.backend,
            )
            or []
        )
    except DDGSException as exc:
        if "no results found" in str(exc).lower():
            return []
        raise ToolExecutionError(
            f"Web search failed for query {params.query!r}: {exc}",
            tool_name="web_search",
        ) from exc
    except Exception as exc:
        raise ToolExecutionError(
            f"Web search failed for query {params.query!r}: {exc}",
            tool_name="web_search",
        ) from exc


def _parse_results(raw_results: list[dict[str, Any]]) -> list[WebSearchResult]:
    results: list[WebSearchResult] = []
    seen_urls: set[str] = set()

    for item in raw_results:
        if not isinstance(item, dict):
            continue
        url = str(item.get("href") or item.get("url") or "").strip()
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)

        title = str(item.get("title") or url).strip()
        snippet = str(item.get("body") or item.get("snippet") or "").strip()
        results.append(WebSearchResult(title=title, url=url, snippet=snippet))

    return results


def create_web_search_tool(
    *,
    timeout: int = 10,
    proxy: str | None = None,
    verify: bool | str = True,
) -> Tool[WebSearchInput, WebSearchOutput]:
    """Create a configured `web_search` Tool instance."""

    def _handler(params: WebSearchInput) -> WebSearchOutput:
        return _execute_web_search(
            params,
            timeout=timeout,
            proxy=proxy,
            verify=verify,
        )

    return Tool(
        name="web_search",
        description=WEB_SEARCH_DESCRIPTION,
        input_model=WebSearchInput,
        output_model=WebSearchOutput,
        handler=_handler,
        tags=("web", "search"),
    )


web_search_tool = create_web_search_tool()
