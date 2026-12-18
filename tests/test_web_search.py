"""Unit tests for the `web_search` tool."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from ddgs.exceptions import DDGSException

from my_agent_tools import (
    ToolExecutionError,
    ToolValidationError,
    web_search,
    web_search_tool,
)


class _FakeDDGS:
    def __init__(
        self,
        *,
        results: list[dict[str, Any]] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._results = results or []
        self._error = error
        self.calls: list[dict[str, Any]] = []

    def text(self, **kwargs: Any) -> list[dict[str, Any]]:
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._results


def test_web_search_returns_structured_and_deduplicated_results() -> None:
    fake = _FakeDDGS(
        results=[
            {
                "title": "Python Docs",
                "href": "https://docs.python.org/3/",
                "body": "Official Python documentation.",
            },
            {
                "title": "Duplicate URL",
                "href": "https://docs.python.org/3/",
                "body": "Should be deduplicated.",
            },
            {
                "title": "Pydantic",
                "href": "https://docs.pydantic.dev/",
                "body": "Data validation using Python type hints.",
            },
            {
                "title": "Missing URL",
                "href": "",
                "body": "Should be skipped.",
            },
        ]
    )

    with patch("my_agent_tools.tools.web.search.DDGS", return_value=fake) as mock_cls:
        output = web_search(
            "  python docs  ",
            max_results=5,
            region="us-en",
            timelimit="m",
            backend="duckduckgo",
            timeout=15,
        )

    mock_cls.assert_called_once_with(proxy=None, timeout=15, verify=True)
    assert fake.calls == [
        {
            "query": "python docs",
            "region": "us-en",
            "safesearch": "moderate",
            "timelimit": "m",
            "max_results": 5,
            "backend": "duckduckgo",
        }
    ]
    assert output.query == "python docs"
    assert output.total_results == 2
    assert output.results[0].url == "https://docs.python.org/3/"
    assert output.results[1].title == "Pydantic"
    assert "1. [Python Docs](https://docs.python.org/3/)" in output.to_markdown()


def test_web_search_empty_results_markdown() -> None:
    fake = _FakeDDGS(results=[])

    with patch("my_agent_tools.tools.web.search.DDGS", return_value=fake):
        output = web_search_tool.run('{"query": "nothing here"}')

    assert output.total_results == 0
    assert output.results == []
    assert output.to_markdown() == 'No results found for "nothing here".'


def test_web_search_handles_ddgs_no_results_exception() -> None:
    fake = _FakeDDGS(error=DDGSException("No results found."))

    with patch("my_agent_tools.tools.web.search.DDGS", return_value=fake):
        output = web_search("xyznonexistentquery12345")

    assert output.total_results == 0
    assert output.results == []


def test_web_search_wraps_ddgs_errors() -> None:
    fake = _FakeDDGS(error=RuntimeError("rate limited"))

    with (
        patch("my_agent_tools.tools.web.search.DDGS", return_value=fake),
        pytest.raises(ToolExecutionError, match="rate limited"),
    ):
        web_search("python")


def test_web_search_rejects_blank_query() -> None:
    with pytest.raises(ToolValidationError):
        web_search_tool.run({"query": "   "})
