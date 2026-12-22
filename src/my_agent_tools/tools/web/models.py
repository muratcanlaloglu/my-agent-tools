"""Pydantic input and output models for web tools."""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


class WebSearchInput(BaseModel):
    """Input parameters for the `web_search` tool."""

    query: str = Field(
        ...,
        min_length=1,
        description=(
            "Search query string. Supports search operators such as site:, filetype:, "
            'and exact "quoted phrases".'
        ),
    )
    max_results: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of search results to return (1-20).",
    )
    region: str = Field(
        default="us-en",
        description="Region/language code such as 'us-en', 'uk-en', 'tr-tr', or 'wt-wt'.",
    )
    safesearch: Literal["on", "moderate", "off"] = Field(
        default="moderate",
        description="Safe search filtering level.",
    )
    timelimit: Literal["d", "w", "m", "y"] | None = Field(
        default=None,
        description="Optional recency filter: 'd' (day), 'w' (week), 'm' (month), or 'y' (year).",
    )
    backend: str = Field(
        default="auto",
        description=(
            "Search backend for ddgs (e.g. 'auto', 'all', 'duckduckgo', 'google', "
            "'bing', 'brave', 'wikipedia')."
        ),
    )

    @field_validator("query")
    @classmethod
    def _strip_query(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("query must not be empty or whitespace only.")
        return stripped


class WebSearchResult(BaseModel):
    """A single web search result."""

    title: str = Field(description="Title of the search result.")
    url: str = Field(description="Destination URL of the search result.")
    snippet: str = Field(default="", description="Short text snippet from the page.")


class WebSearchOutput(BaseModel):
    """Structured output returned by `web_search`."""

    query: str = Field(description="Executed search query.")
    results: list[WebSearchResult] = Field(
        default_factory=list,
        description="Ordered list of search results.",
    )
    total_results: int = Field(description="Number of returned search results.")

    def to_markdown(self) -> str:
        """Render search results as compact Markdown suitable for LLM prompts."""
        if not self.results:
            return f'No results found for "{self.query}".'

        lines = [f'Search results for "{self.query}":']
        for idx, item in enumerate(self.results, start=1):
            lines.append(f"{idx}. [{item.title}]({item.url})")
            if item.snippet:
                lines.append(f"   {item.snippet}")
        return "\n".join(lines)


class ReadPageInput(BaseModel):
    """Input parameters for the `read_page` tool."""

    url: str = Field(
        ...,
        description="HTTP or HTTPS URL of the web page to fetch and extract readable content from.",
    )
    max_chars: int = Field(
        default=15_000,
        ge=500,
        le=100_000,
        description="Maximum number of characters to return from the page content.",
    )
    include_links: bool = Field(
        default=False,
        description="Whether to keep inline hyperlinks in the extracted Markdown content.",
    )

    @field_validator("url")
    @classmethod
    def _validate_http_url(cls, value: str) -> str:
        stripped = value.strip()
        parsed = urlparse(stripped)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("url must be a valid http:// or https:// URL.")
        return stripped


class ReadPageOutput(BaseModel):
    """Structured output returned by `read_page`."""

    url: str = Field(description="Final resolved URL of the fetched page.")
    title: str | None = Field(default=None, description="Extracted page title, if available.")
    content: str = Field(description="Readable page content formatted as Markdown or plain text.")
    content_type: str = Field(description="Normalized MIME content type of the response.")
    char_count: int = Field(description="Character length of the returned content.")
    truncated: bool = Field(
        default=False,
        description="True if the content was truncated to fit max_chars.",
    )

    def to_markdown(self) -> str:
        """Render the fetched page with metadata header for LLM prompts."""
        header = [f"# {self.title}" if self.title else "# Page Content", f"URL: {self.url}"]
        if self.truncated:
            header.append(f"Note: Content truncated to {self.char_count} characters.")
        return "\n".join(header) + "\n\n" + self.content


class SearchNewsInput(BaseModel):
    """Input parameters for the `search_news` tool."""

    query: str = Field(
        ...,
        min_length=1,
        description="News search query string.",
    )
    max_results: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of news articles to return (1-20).",
    )
    region: str = Field(
        default="us-en",
        description="Region/language code such as 'us-en', 'uk-en', 'tr-tr', or 'wt-wt'.",
    )
    safesearch: Literal["on", "moderate", "off"] = Field(
        default="moderate",
        description="Safe search filtering level.",
    )
    timelimit: Literal["d", "w", "m"] | None = Field(
        default=None,
        description="Optional recency filter: 'd' (day), 'w' (week), or 'm' (month).",
    )
    backend: str = Field(
        default="auto",
        description="News backend for ddgs (e.g. 'auto', 'bing', 'duckduckgo', 'yahoo').",
    )

    @field_validator("query")
    @classmethod
    def _strip_query(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("query must not be empty or whitespace only.")
        return stripped


class NewsSearchResult(BaseModel):
    """A single news search result."""

    title: str = Field(description="Headline of the news article.")
    url: str = Field(description="Article URL.")
    source: str | None = Field(default=None, description="Publisher or news source.")
    date: str | None = Field(default=None, description="Publication timestamp or date.")
    snippet: str = Field(default="", description="Short article excerpt.")


class SearchNewsOutput(BaseModel):
    """Structured output returned by `search_news`."""

    query: str = Field(description="Executed news query.")
    results: list[NewsSearchResult] = Field(
        default_factory=list,
        description="Ordered list of news results.",
    )
    total_results: int = Field(description="Number of returned news results.")

    def to_markdown(self) -> str:
        """Render news results as compact Markdown."""
        if not self.results:
            return f'No news found for "{self.query}".'

        lines = [f'News results for "{self.query}":']
        for idx, item in enumerate(self.results, start=1):
            meta = [part for part in (item.source, item.date) if part]
            suffix = f" ({' · '.join(meta)})" if meta else ""
            lines.append(f"{idx}. [{item.title}]({item.url}){suffix}")
            if item.snippet:
                lines.append(f"   {item.snippet}")
        return "\n".join(lines)


class SearchVideosInput(BaseModel):
    """Input parameters for the `search_videos` tool."""

    query: str = Field(
        ...,
        min_length=1,
        description="Video search query string.",
    )
    max_results: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of videos to return (1-20).",
    )
    region: str = Field(
        default="us-en",
        description="Region/language code such as 'us-en', 'uk-en', 'tr-tr', or 'wt-wt'.",
    )
    safesearch: Literal["on", "moderate", "off"] = Field(
        default="moderate",
        description="Safe search filtering level.",
    )
    timelimit: Literal["d", "w", "m"] | None = Field(
        default=None,
        description="Optional recency filter: 'd' (day), 'w' (week), or 'm' (month).",
    )
    duration: Literal["short", "medium", "long"] | None = Field(
        default=None,
        description="Optional duration filter: 'short', 'medium', or 'long'.",
    )
    resolution: Literal["high", "standard"] | None = Field(
        default=None,
        description="Optional resolution filter: 'high' or 'standard'.",
    )
    backend: str = Field(
        default="auto",
        description="Video backend for ddgs (e.g. 'auto', 'duckduckgo').",
    )

    @field_validator("query")
    @classmethod
    def _strip_query(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("query must not be empty or whitespace only.")
        return stripped


class VideoSearchResult(BaseModel):
    """A single video search result."""

    title: str = Field(description="Video title.")
    url: str = Field(description="Video URL.")
    duration: str | None = Field(default=None, description="Video duration.")
    publisher: str | None = Field(default=None, description="Hosting platform (e.g. YouTube).")
    uploader: str | None = Field(default=None, description="Channel or uploader name.")
    published: str | None = Field(default=None, description="Publication date.")
    description: str = Field(default="", description="Short video description.")


class SearchVideosOutput(BaseModel):
    """Structured output returned by `search_videos`."""

    query: str = Field(description="Executed video query.")
    results: list[VideoSearchResult] = Field(
        default_factory=list,
        description="Ordered list of video results.",
    )
    total_results: int = Field(description="Number of returned video results.")

    def to_markdown(self) -> str:
        """Render video results as compact Markdown."""
        if not self.results:
            return f'No videos found for "{self.query}".'

        lines = [f'Video results for "{self.query}":']
        for idx, item in enumerate(self.results, start=1):
            meta = [
                part
                for part in (item.uploader or item.publisher, item.duration, item.published)
                if part
            ]
            suffix = f" ({' · '.join(meta)})" if meta else ""
            lines.append(f"{idx}. [{item.title}]({item.url}){suffix}")
            if item.description:
                lines.append(f"   {item.description}")
        return "\n".join(lines)


class FetchRssInput(BaseModel):
    """Input parameters for `fetch_rss`."""

    url: str = Field(
        ...,
        description="HTTP or HTTPS URL of an RSS or Atom feed.",
    )
    max_items: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of feed entries to return (1-50).",
    )

    @field_validator("url")
    @classmethod
    def _validate_http_url(cls, value: str) -> str:
        stripped = value.strip()
        parsed = urlparse(stripped)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("url must be a valid http:// or https:// URL.")
        return stripped


class RssItem(BaseModel):
    """A single entry parsed from an RSS or Atom feed."""

    title: str = Field(description="Entry title.")
    url: str | None = Field(default=None, description="Entry link URL.")
    published: str | None = Field(default=None, description="Publication or update timestamp.")
    author: str | None = Field(default=None, description="Entry author, if available.")
    summary: str = Field(default="", description="Plain-text summary or excerpt.")


class FetchRssOutput(BaseModel):
    """Structured output returned by `fetch_rss`."""

    url: str = Field(description="Final resolved feed URL.")
    feed_title: str | None = Field(default=None, description="Title of the feed.")
    feed_description: str | None = Field(default=None, description="Feed subtitle or description.")
    items: list[RssItem] = Field(default_factory=list, description="Parsed feed items.")
    total_items: int = Field(description="Number of returned feed items.")

    def to_markdown(self) -> str:
        """Render the feed items as compact Markdown."""
        header = self.feed_title or self.url
        if not self.items:
            return f"No entries found in feed '{header}'."

        lines = [f"# {header}"]
        if self.feed_description:
            lines.append(self.feed_description)
        lines.append("")
        for idx, item in enumerate(self.items, start=1):
            label = f"[{item.title}]({item.url})" if item.url else item.title
            meta = [part for part in (item.author, item.published) if part]
            suffix = f" ({' · '.join(meta)})" if meta else ""
            lines.append(f"{idx}. {label}{suffix}")
            if item.summary:
                lines.append(f"   {item.summary}")
        return "\n".join(lines)


class HttpRequestInput(BaseModel):
    """Input parameters for `http_request`."""

    url: str = Field(..., description="HTTP or HTTPS endpoint URL.")
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"] = Field(
        default="GET",
        description="HTTP method to send.",
    )
    headers: dict[str, str] | None = Field(
        default=None,
        description="Optional HTTP request headers.",
    )
    params: dict[str, str | int | float | bool] | None = Field(
        default=None,
        description="Optional URL query parameters.",
    )
    json_body: dict[str, Any] | list[Any] | None = Field(
        default=None,
        description="Optional JSON payload to send as the request body.",
    )
    body: str | None = Field(
        default=None,
        description="Optional raw text request body (ignored if json_body is provided).",
    )
    max_chars: int = Field(
        default=15_000,
        ge=200,
        le=100_000,
        description="Maximum number of response body characters to return.",
    )

    @field_validator("url")
    @classmethod
    def _validate_http_url(cls, value: str) -> str:
        stripped = value.strip()
        parsed = urlparse(stripped)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("url must be a valid http:// or https:// URL.")
        return stripped


class HttpRequestOutput(BaseModel):
    """Structured output returned by `http_request`."""

    url: str = Field(description="Final resolved response URL.")
    method: str = Field(description="HTTP method executed.")
    status_code: int = Field(description="HTTP status code.")
    ok: bool = Field(description="True if status_code is between 200 and 399.")
    content_type: str = Field(description="Normalized MIME content type of the response.")
    headers: dict[str, str] = Field(
        default_factory=dict,
        description="Response headers.",
    )
    body: str = Field(default="", description="Decoded response body (pretty-printed if JSON).")
    truncated: bool = Field(default=False, description="True if response body was truncated.")

    def to_markdown(self) -> str:
        """Render HTTP response summary and body."""
        lines = [
            f"{self.method} {self.url} -> {self.status_code}",
            f"Content-Type: {self.content_type or 'unknown'}",
        ]
        if self.truncated:
            lines.append("Note: Response body truncated.")
        if self.body:
            lines.append("")
            lines.append(self.body)
        return "\n".join(lines)
