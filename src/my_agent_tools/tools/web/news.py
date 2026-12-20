"""News search tool powered by `ddgs`."""

from __future__ import annotations

from typing import Any, Literal

from ddgs import DDGS
from ddgs.exceptions import DDGSException

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.web.models import (
    NewsSearchResult,
    SearchNewsInput,
    SearchNewsOutput,
)

SEARCH_NEWS_DESCRIPTION = (
    "Search recent news articles with headlines, sources, dates, URLs, and snippets. "
    "Best for current events and time-sensitive updates."
)


def search_news(
    query: str,
    *,
    max_results: int = 5,
    region: str = "us-en",
    safesearch: Literal["on", "moderate", "off"] = "moderate",
    timelimit: Literal["d", "w", "m"] | None = None,
    backend: str = "auto",
    timeout: int = 10,
    proxy: str | None = None,
    verify: bool | str = True,
) -> SearchNewsOutput:
    """Search news articles using `ddgs` and return structured results."""
    params = SearchNewsInput(
        query=query,
        max_results=max_results,
        region=region,
        safesearch=safesearch,
        timelimit=timelimit,
        backend=backend,
    )
    return _execute_search_news(
        params,
        timeout=timeout,
        proxy=proxy,
        verify=verify,
    )


def _execute_search_news(
    params: SearchNewsInput,
    *,
    timeout: int = 10,
    proxy: str | None = None,
    verify: bool | str = True,
) -> SearchNewsOutput:
    client = DDGS(proxy=proxy, timeout=timeout, verify=verify)
    try:
        raw_results = (
            client.news(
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
            return SearchNewsOutput(query=params.query, results=[], total_results=0)
        raise ToolExecutionError(
            f"News search failed for query {params.query!r}: {exc}",
            tool_name="search_news",
        ) from exc
    except Exception as exc:
        raise ToolExecutionError(
            f"News search failed for query {params.query!r}: {exc}",
            tool_name="search_news",
        ) from exc

    results = _parse_news_results(raw_results)
    return SearchNewsOutput(
        query=params.query,
        results=results,
        total_results=len(results),
    )


def _parse_news_results(raw_results: list[dict[str, Any]]) -> list[NewsSearchResult]:
    results: list[NewsSearchResult] = []
    seen_urls: set[str] = set()

    for item in raw_results:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or item.get("href") or "").strip()
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)

        title = str(item.get("title") or url).strip()
        source = _clean_optional(item.get("source"))
        date = _clean_optional(item.get("date"))
        snippet = str(item.get("body") or item.get("excerpt") or "").strip()
        results.append(
            NewsSearchResult(
                title=title,
                url=url,
                source=source,
                date=date,
                snippet=snippet,
            )
        )

    return results


def _clean_optional(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def create_search_news_tool(
    *,
    timeout: int = 10,
    proxy: str | None = None,
    verify: bool | str = True,
) -> Tool[SearchNewsInput, SearchNewsOutput]:
    """Create a configured `search_news` Tool instance."""

    def _handler(params: SearchNewsInput) -> SearchNewsOutput:
        return _execute_search_news(
            params,
            timeout=timeout,
            proxy=proxy,
            verify=verify,
        )

    return Tool(
        name="search_news",
        description=SEARCH_NEWS_DESCRIPTION,
        input_model=SearchNewsInput,
        output_model=SearchNewsOutput,
        handler=_handler,
        tags=("web", "news"),
    )


search_news_tool = create_search_news_tool()
