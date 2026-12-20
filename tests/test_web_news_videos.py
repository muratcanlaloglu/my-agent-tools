"""Unit tests for `search_news` and `search_videos` tools."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from ddgs.exceptions import DDGSException

from my_agent_tools import (
    ToolExecutionError,
    ToolValidationError,
    search_news,
    search_news_tool,
    search_videos,
    search_videos_tool,
)


class _FakeDDGS:
    def __init__(
        self,
        *,
        news_results: list[dict[str, Any]] | None = None,
        video_results: list[dict[str, Any]] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._news = news_results or []
        self._videos = video_results or []
        self._error = error
        self.calls: list[dict[str, Any]] = []

    def news(self, **kwargs: Any) -> list[dict[str, Any]]:
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._news

    def videos(self, **kwargs: Any) -> list[dict[str, Any]]:
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._videos


def test_search_news_parses_and_deduplicates() -> None:
    fake = _FakeDDGS(
        news_results=[
            {
                "title": "Python 3.14 Released",
                "url": "https://news.example.com/py314",
                "source": "Python Insider",
                "date": "2026-12-20",
                "body": "Highlights from the latest Python release.",
            },
            {
                "title": "Duplicate",
                "url": "https://news.example.com/py314",
                "source": "Dup",
                "date": "2026-12-20",
                "body": "Duplicate item.",
            },
            {
                "title": "Missing URL",
                "url": "",
                "body": "Skip me.",
            },
        ]
    )

    with patch("my_agent_tools.tools.web.news.DDGS", return_value=fake):
        output = search_news("  python release  ", max_results=3, timelimit="w")

    assert fake.calls == [
        {
            "query": "python release",
            "region": "us-en",
            "safesearch": "moderate",
            "timelimit": "w",
            "max_results": 3,
            "backend": "auto",
        }
    ]
    assert output.total_results == 1
    assert output.results[0].source == "Python Insider"
    assert output.results[0].date == "2026-12-20"
    md = output.to_markdown()
    assert "[Python 3.14 Released](https://news.example.com/py314)" in md
    assert "Python Insider · 2026-12-20" in md


def test_search_news_handles_no_results_and_errors() -> None:
    no_res = _FakeDDGS(error=DDGSException("No results found."))
    with patch("my_agent_tools.tools.web.news.DDGS", return_value=no_res):
        output = search_news_tool.run({"query": "nothing"})
    assert output.total_results == 0
    assert output.to_markdown() == 'No news found for "nothing".'

    err = _FakeDDGS(error=RuntimeError("network down"))
    with (
        patch("my_agent_tools.tools.web.news.DDGS", return_value=err),
        pytest.raises(ToolExecutionError, match="network down"),
    ):
        search_news("ai")

    with pytest.raises(ToolValidationError):
        search_news_tool.run({"query": "   "})


def test_search_videos_parses_filters_and_formats() -> None:
    fake = _FakeDDGS(
        video_results=[
            {
                "title": "Pydantic v2 Deep Dive",
                "content": "https://www.youtube.com/watch?v=abc123",
                "duration": "18:42",
                "publisher": "YouTube",
                "uploader": "Python Channel",
                "published": "2026-11-10",
                "description": "Walkthrough of Pydantic v2 features.",
            },
            {
                "title": "Duplicate",
                "content": "https://www.youtube.com/watch?v=abc123",
            },
        ]
    )

    with patch("my_agent_tools.tools.web.videos.DDGS", return_value=fake):
        output = search_videos(
            "pydantic v2",
            max_results=4,
            duration="medium",
            resolution="high",
            timelimit="m",
        )

    assert fake.calls == [
        {
            "query": "pydantic v2",
            "region": "us-en",
            "safesearch": "moderate",
            "timelimit": "m",
            "max_results": 4,
            "backend": "auto",
            "duration": "medium",
            "resolution": "high",
        }
    ]
    assert output.total_results == 1
    assert output.results[0].url == "https://www.youtube.com/watch?v=abc123"
    assert output.results[0].duration == "18:42"
    assert output.results[0].uploader == "Python Channel"
    md = output.to_markdown()
    assert "[Pydantic v2 Deep Dive](https://www.youtube.com/watch?v=abc123)" in md
    assert "Python Channel · 18:42 · 2026-11-10" in md


def test_search_videos_handles_no_results_and_errors() -> None:
    no_res = _FakeDDGS(error=DDGSException("No results found."))
    with patch("my_agent_tools.tools.web.videos.DDGS", return_value=no_res):
        output = search_videos_tool.run({"query": "nothing"})
    assert output.total_results == 0
    assert output.to_markdown() == 'No videos found for "nothing".'

    err = _FakeDDGS(error=RuntimeError("blocked"))
    with (
        patch("my_agent_tools.tools.web.videos.DDGS", return_value=err),
        pytest.raises(ToolExecutionError, match="blocked"),
    ):
        search_videos("python")

    with pytest.raises(ToolValidationError):
        search_videos_tool.run({"query": ""})
