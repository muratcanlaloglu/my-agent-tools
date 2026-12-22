"""RSS and Atom feed fetcher tool."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import httpx
from bs4 import BeautifulSoup

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.web.models import FetchRssInput, FetchRssOutput, RssItem

FETCH_RSS_DESCRIPTION = (
    "Fetch and parse an RSS 2.0 or Atom XML feed from a URL, returning recent entries "
    "with titles, links, dates, authors, and cleaned plain-text summaries."
)

DEFAULT_TIMEOUT = 15.0
DEFAULT_MAX_BYTES = 5_000_000
_SUMMARY_MAX_CHARS = 500
_WHITESPACE_RE = re.compile(r"\s+")


def fetch_rss(
    url: str,
    *,
    max_items: int = 10,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    client: httpx.Client | None = None,
) -> FetchRssOutput:
    """Fetch and parse an RSS or Atom feed from `url`."""
    params = FetchRssInput(url=url, max_items=max_items)
    return _execute_fetch_rss(
        params,
        timeout=timeout,
        max_bytes=max_bytes,
        client=client,
    )


def _execute_fetch_rss(
    params: FetchRssInput,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    client: httpx.Client | None = None,
) -> FetchRssOutput:
    headers = {
        "User-Agent": "my-agent-tools/0.1",
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9",
    }

    owns_client = client is None
    http_client = client or httpx.Client(follow_redirects=True, timeout=timeout)
    try:
        with http_client.stream("GET", params.url, headers=headers) as response:
            response.raise_for_status()
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                if not chunk:
                    continue
                remaining = max_bytes - total
                if remaining <= 0:
                    break
                if len(chunk) > remaining:
                    chunks.append(chunk[:remaining])
                    break
                chunks.append(chunk)
                total += len(chunk)
            raw_bytes = b"".join(chunks)
            final_url = str(response.url)
    except httpx.HTTPStatusError as exc:
        raise ToolExecutionError(
            f"HTTP {exc.response.status_code} while fetching feed {params.url}.",
            tool_name="fetch_rss",
        ) from exc
    except httpx.HTTPError as exc:
        raise ToolExecutionError(
            f"Request error while fetching feed {params.url}: {exc}",
            tool_name="fetch_rss",
        ) from exc
    finally:
        if owns_client:
            http_client.close()

    try:
        root = ET.fromstring(raw_bytes)
    except ET.ParseError as exc:
        raise ToolExecutionError(
            f"Invalid XML in feed {final_url}: {exc}",
            tool_name="fetch_rss",
        ) from exc

    root_tag = _local_name(root.tag)
    if root_tag == "feed":
        feed_title, feed_description, items = _parse_atom(root, max_items=params.max_items)
    elif root_tag in {"rss", "rdf"}:
        feed_title, feed_description, items = _parse_rss(root, max_items=params.max_items)
    else:
        raise ToolExecutionError(
            f"Unsupported feed root element <{root_tag}> in {final_url}.",
            tool_name="fetch_rss",
        )

    return FetchRssOutput(
        url=final_url,
        feed_title=feed_title,
        feed_description=feed_description,
        items=items,
        total_items=len(items),
    )


def _parse_rss(
    root: ET.Element,
    *,
    max_items: int,
) -> tuple[str | None, str | None, list[RssItem]]:
    found_channel = _find_child(root, "channel")
    channel = found_channel if found_channel is not None else root
    feed_title = _child_text(channel, "title")
    feed_description = _clean_html(_child_text(channel, "description"))

    raw_items = [child for child in channel if _local_name(child.tag) == "item"]
    if not raw_items:
        raw_items = [elem for elem in root if _local_name(elem.tag) == "item"]

    items: list[RssItem] = []
    for elem in raw_items[:max_items]:
        title = _child_text(elem, "title") or "(Untitled)"
        link = _child_text(elem, "link")
        published = _child_text(elem, "pubDate") or _child_text(elem, "date")
        author = _child_text(elem, "author") or _child_text(elem, "creator")
        raw_summary = _child_text(elem, "description") or _child_text(elem, "encoded")
        summary = _truncate_summary(_clean_html(raw_summary))
        items.append(
            RssItem(
                title=title,
                url=link,
                published=published,
                author=author,
                summary=summary,
            )
        )
    return feed_title, feed_description, items


def _parse_atom(
    root: ET.Element,
    *,
    max_items: int,
) -> tuple[str | None, str | None, list[RssItem]]:
    feed_title = _child_text(root, "title")
    feed_description = _clean_html(_child_text(root, "subtitle"))

    entries = [child for child in root if _local_name(child.tag) == "entry"]
    items: list[RssItem] = []
    for entry in entries[:max_items]:
        title = _child_text(entry, "title") or "(Untitled)"
        link = _extract_atom_link(entry)
        published = _child_text(entry, "published") or _child_text(entry, "updated")
        author_elem = _find_child(entry, "author")
        author = _child_text(author_elem, "name") if author_elem is not None else None
        raw_summary = _child_text(entry, "summary") or _child_text(entry, "content")
        summary = _truncate_summary(_clean_html(raw_summary))
        items.append(
            RssItem(
                title=title,
                url=link,
                published=published,
                author=author,
                summary=summary,
            )
        )
    return feed_title, feed_description, items


def _extract_atom_link(entry: ET.Element) -> str | None:
    fallback: str | None = None
    for child in entry:
        if _local_name(child.tag) != "link":
            continue
        href = (child.attrib.get("href") or "").strip()
        if not href:
            continue
        rel = (child.attrib.get("rel") or "alternate").strip().lower()
        if rel == "alternate":
            return href
        if fallback is None:
            fallback = href
    return fallback


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _find_child(parent: ET.Element, name: str) -> ET.Element | None:
    target = name.lower()
    for child in parent:
        if _local_name(child.tag) == target:
            return child
    return None


def _child_text(parent: ET.Element, name: str) -> str | None:
    child = _find_child(parent, name)
    if child is None:
        return None
    text = "".join(child.itertext()).strip()
    return _WHITESPACE_RE.sub(" ", text) if text else None


def _clean_html(raw: str | None) -> str | None:
    if not raw:
        return None
    if "<" in raw and ">" in raw:
        text = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
    else:
        text = raw
    cleaned = _WHITESPACE_RE.sub(" ", text).strip()
    return cleaned or None


def _truncate_summary(text: str | None) -> str:
    if not text:
        return ""
    if len(text) <= _SUMMARY_MAX_CHARS:
        return text
    return text[: _SUMMARY_MAX_CHARS - 3].rstrip() + "..."


def create_fetch_rss_tool(
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    client: httpx.Client | None = None,
) -> Tool[FetchRssInput, FetchRssOutput]:
    """Create a configured `fetch_rss` Tool instance."""

    def _handler(params: FetchRssInput) -> FetchRssOutput:
        return _execute_fetch_rss(
            params,
            timeout=timeout,
            max_bytes=max_bytes,
            client=client,
        )

    return Tool(
        name="fetch_rss",
        description=FETCH_RSS_DESCRIPTION,
        input_model=FetchRssInput,
        output_model=FetchRssOutput,
        handler=_handler,
        tags=("web", "rss"),
    )


fetch_rss_tool = create_fetch_rss_tool()
