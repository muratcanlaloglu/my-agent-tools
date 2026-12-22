"""Unit tests for `fetch_rss` and `http_request` tools."""

from __future__ import annotations

import json

import httpx
import pytest

from my_agent_tools import (
    ToolExecutionError,
    ToolValidationError,
    create_http_request_tool,
    fetch_rss,
    fetch_rss_tool,
    http_request,
    http_request_tool,
)


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/">
  <channel>
    <title>Tech Blog</title>
    <description>Latest engineering posts</description>
    <item>
      <title>Building Agent Tools</title>
      <link>https://blog.example.com/agent-tools</link>
      <pubDate>Tue, 22 Dec 2026 10:00:00 GMT</pubDate>
      <dc:creator>Ada</dc:creator>
      <description>&lt;p&gt;A &lt;b&gt;practical&lt;/b&gt; guide.&lt;/p&gt;</description>
    </item>
    <item>
      <title>Second Post</title>
      <link>https://blog.example.com/second</link>
      <description>Short summary.</description>
    </item>
  </channel>
</rss>
"""

SAMPLE_ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Releases Feed</title>
  <subtitle>Version updates</subtitle>
  <entry>
    <title>v1.0.0</title>
    <link rel="alternate" href="https://example.com/releases/1.0.0"/>
    <updated>2026-12-20T12:00:00Z</updated>
    <author><name>Maintainer</name></author>
    <summary>First stable release.</summary>
  </entry>
</feed>
"""


def test_fetch_rss_parses_rss_and_atom_feeds() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/rss.xml":
            return httpx.Response(200, text=SAMPLE_RSS, request=request)
        return httpx.Response(200, text=SAMPLE_ATOM, request=request)

    with _mock_client(handler) as client:
        rss_out = fetch_rss("https://blog.example.com/rss.xml", max_items=1, client=client)
        atom_out = fetch_rss("https://example.com/atom.xml", client=client)

    assert rss_out.feed_title == "Tech Blog"
    assert rss_out.total_items == 1
    assert rss_out.items[0].title == "Building Agent Tools"
    assert rss_out.items[0].author == "Ada"
    assert rss_out.items[0].summary == "A practical guide."
    assert "# Tech Blog" in rss_out.to_markdown()

    assert atom_out.feed_title == "Releases Feed"
    assert atom_out.total_items == 1
    assert atom_out.items[0].url == "https://example.com/releases/1.0.0"
    assert atom_out.items[0].author == "Maintainer"


def test_fetch_rss_errors_and_validation() -> None:
    def bad_xml(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>not a feed", request=request)

    with (
        _mock_client(bad_xml) as client,
        pytest.raises(ToolExecutionError, match="Invalid XML"),
    ):
        fetch_rss("https://example.com/feed", client=client)

    with pytest.raises(ToolValidationError):
        fetch_rss_tool.run({"url": "ftp://example.com/feed.xml"})


def test_http_request_get_post_and_non_2xx_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            data = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                201,
                json={"created": data, "query": dict(request.url.params)},
                request=request,
            )
        if request.url.path == "/missing":
            return httpx.Response(404, json={"detail": "Not found"}, request=request)
        return httpx.Response(200, text="hello world", request=request)

    with _mock_client(handler) as client:
        post_out = http_request(
            "https://api.example.com/items",
            method="POST",
            params={"dry_run": False},
            json_body={"name": "widget"},
            client=client,
        )
        missing_out = http_request("https://api.example.com/missing", client=client)

    assert post_out.status_code == 201
    assert post_out.ok is True
    assert '"name": "widget"' in post_out.body
    assert "POST https://api.example.com/items" in post_out.to_markdown()

    assert missing_out.status_code == 404
    assert missing_out.ok is False
    assert "Not found" in missing_out.body


def test_http_request_guardrails_and_truncation() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="x" * 1000, request=request)

    with _mock_client(handler) as client:
        tool = create_http_request_tool(
            allowed_methods={"GET"},
            allowed_domains={"api.example.com"},
            client=client,
        )

        out = tool.run({"url": "https://api.example.com/data", "max_chars": 250})
        assert out.truncated is True
        assert len(out.body) == 250

        with pytest.raises(ToolExecutionError, match="not allowed"):
            tool.run({"url": "https://api.example.com/data", "method": "DELETE"})

        with pytest.raises(ToolExecutionError, match="allowed domains"):
            tool.run({"url": "https://other.org/data"})

    with pytest.raises(ToolValidationError):
        http_request_tool.run({"url": "file:///etc/passwd"})
