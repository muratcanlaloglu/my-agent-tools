"""Video search tool powered by `ddgs`."""

from __future__ import annotations

from typing import Any, Literal

from ddgs import DDGS
from ddgs.exceptions import DDGSException

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.web.models import (
    SearchVideosInput,
    SearchVideosOutput,
    VideoSearchResult,
)

SEARCH_VIDEOS_DESCRIPTION = (
    "Search for videos (e.g. YouTube tutorials, talks, demos) with titles, URLs, "
    "durations, uploaders, and descriptions."
)


def search_videos(
    query: str,
    *,
    max_results: int = 5,
    region: str = "us-en",
    safesearch: Literal["on", "moderate", "off"] = "moderate",
    timelimit: Literal["d", "w", "m"] | None = None,
    duration: Literal["short", "medium", "long"] | None = None,
    resolution: Literal["high", "standard"] | None = None,
    backend: str = "auto",
    timeout: int = 10,
    proxy: str | None = None,
    verify: bool | str = True,
) -> SearchVideosOutput:
    """Search videos using `ddgs` and return structured results."""
    params = SearchVideosInput(
        query=query,
        max_results=max_results,
        region=region,
        safesearch=safesearch,
        timelimit=timelimit,
        duration=duration,
        resolution=resolution,
        backend=backend,
    )
    return _execute_search_videos(
        params,
        timeout=timeout,
        proxy=proxy,
        verify=verify,
    )


def _execute_search_videos(
    params: SearchVideosInput,
    *,
    timeout: int = 10,
    proxy: str | None = None,
    verify: bool | str = True,
) -> SearchVideosOutput:
    client = DDGS(proxy=proxy, timeout=timeout, verify=verify)
    kwargs: dict[str, Any] = {
        "query": params.query,
        "region": params.region,
        "safesearch": params.safesearch,
        "timelimit": params.timelimit,
        "max_results": params.max_results,
        "backend": params.backend,
    }
    if params.duration is not None:
        kwargs["duration"] = params.duration
    if params.resolution is not None:
        kwargs["resolution"] = params.resolution

    try:
        raw_results = client.videos(**kwargs) or []
    except DDGSException as exc:
        if "no results found" in str(exc).lower():
            return SearchVideosOutput(query=params.query, results=[], total_results=0)
        raise ToolExecutionError(
            f"Video search failed for query {params.query!r}: {exc}",
            tool_name="search_videos",
        ) from exc
    except Exception as exc:
        raise ToolExecutionError(
            f"Video search failed for query {params.query!r}: {exc}",
            tool_name="search_videos",
        ) from exc

    results = _parse_video_results(raw_results)
    return SearchVideosOutput(
        query=params.query,
        results=results,
        total_results=len(results),
    )


def _parse_video_results(raw_results: list[dict[str, Any]]) -> list[VideoSearchResult]:
    results: list[VideoSearchResult] = []
    seen_urls: set[str] = set()

    for item in raw_results:
        if not isinstance(item, dict):
            continue
        url = str(item.get("content") or item.get("embed_url") or item.get("url") or "").strip()
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)

        title = str(item.get("title") or url).strip()
        results.append(
            VideoSearchResult(
                title=title,
                url=url,
                duration=_clean_optional(item.get("duration")),
                publisher=_clean_optional(item.get("publisher")),
                uploader=_clean_optional(item.get("uploader")),
                published=_clean_optional(item.get("published")),
                description=str(item.get("description") or "").strip(),
            )
        )

    return results


def _clean_optional(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def create_search_videos_tool(
    *,
    timeout: int = 10,
    proxy: str | None = None,
    verify: bool | str = True,
) -> Tool[SearchVideosInput, SearchVideosOutput]:
    """Create a configured `search_videos` Tool instance."""

    def _handler(params: SearchVideosInput) -> SearchVideosOutput:
        return _execute_search_videos(
            params,
            timeout=timeout,
            proxy=proxy,
            verify=verify,
        )

    return Tool(
        name="search_videos",
        description=SEARCH_VIDEOS_DESCRIPTION,
        input_model=SearchVideosInput,
        output_model=SearchVideosOutput,
        handler=_handler,
        tags=("web", "videos"),
    )


search_videos_tool = create_search_videos_tool()
