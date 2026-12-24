"""Web page reader tool that fetches a URL and extracts clean Markdown/text."""

from __future__ import annotations

import json
import re

import httpx
import trafilatura
from bs4 import BeautifulSoup
from ddgs import DDGS

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.documents.pdf import extract_pdf_bytes
from my_agent_tools.tools.web.models import ReadPageInput, ReadPageOutput

READ_PAGE_DESCRIPTION = (
    "Fetch a web page by URL and extract its main readable content as clean Markdown or text. "
    "Best used after `web_search` to read documentation, articles, or reference pages in detail."
)

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DEFAULT_TIMEOUT = 15.0
DEFAULT_MAX_BYTES = 5_000_000

_HTML_MIME_TYPES = {"text/html", "application/xhtml+xml"}
_FALLBACK_STATUS_CODES = {401, 403, 429, 503}
_TEXT_MIME_TYPES = {
    "text/plain",
    "text/markdown",
    "text/csv",
    "text/xml",
    "application/xml",
}
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def read_page(
    url: str,
    *,
    max_chars: int = 15_000,
    include_links: bool = False,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    user_agent: str = DEFAULT_USER_AGENT,
    client: httpx.Client | None = None,
    ddgs_fallback: bool | None = None,
) -> ReadPageOutput:
    """Fetch a URL and extract readable Markdown or text content."""
    params = ReadPageInput(
        url=url,
        max_chars=max_chars,
        include_links=include_links,
    )
    return _execute_read_page(
        params,
        timeout=timeout,
        max_bytes=max_bytes,
        user_agent=user_agent,
        client=client,
        ddgs_fallback=ddgs_fallback,
    )


def _execute_read_page(
    params: ReadPageInput,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    user_agent: str = DEFAULT_USER_AGENT,
    client: httpx.Client | None = None,
    ddgs_fallback: bool | None = None,
) -> ReadPageOutput:
    use_fallback = (client is None) if ddgs_fallback is None else ddgs_fallback
    headers = {
        "User-Agent": user_agent,
        "Accept": (
            "text/html,application/xhtml+xml,text/markdown,"
            "text/plain,application/json;q=0.9,*/*;q=0.8"
        ),
        "Accept-Language": "en-US,en;q=0.9,tr;q=0.8",
    }

    try:
        raw_bytes, final_url, content_type, encoding = _fetch_url(
            params.url,
            headers=headers,
            timeout=timeout,
            max_bytes=max_bytes,
            client=client,
        )
    except _FallbackEligibleHTTPError as exc:
        if use_fallback:
            fallback_output = _try_ddgs_extract(
                params.url,
                timeout=timeout,
                max_chars=params.max_chars,
            )
            if fallback_output is not None:
                return fallback_output
        raise ToolExecutionError(str(exc), tool_name="read_page") from exc

    if content_type == "application/pdf" or raw_bytes.startswith(b"%PDF-"):
        extracted_pdf = extract_pdf_bytes(
            raw_bytes,
            max_chars=params.max_chars,
            tool_name="read_page",
        )
        return ReadPageOutput(
            url=final_url,
            title=extracted_pdf.title,
            content=extracted_pdf.content,
            content_type="application/pdf",
            char_count=len(extracted_pdf.content),
            truncated=extracted_pdf.truncated,
        )

    text = raw_bytes.decode(encoding or "utf-8", errors="replace")
    title: str | None = None

    if content_type in _HTML_MIME_TYPES or (not content_type and _looks_like_html(text)):
        title, content = _extract_html_content(
            text,
            url=final_url,
            include_links=params.include_links,
        )
        content_type = content_type or "text/html"
    elif content_type == "application/json" or content_type.endswith("+json"):
        content = _format_json(text)
    elif content_type in _TEXT_MIME_TYPES or content_type.startswith("text/"):
        content = _normalize_whitespace(text)
    else:
        raise ToolExecutionError(
            f"Unsupported content type '{content_type}' for URL {final_url}.",
            tool_name="read_page",
        )

    if not content:
        if use_fallback:
            fallback_output = _try_ddgs_extract(
                final_url,
                timeout=timeout,
                max_chars=params.max_chars,
                title=title,
            )
            if fallback_output is not None:
                return fallback_output
        raise ToolExecutionError(
            f"No readable content could be extracted from {final_url}.",
            tool_name="read_page",
        )

    content, truncated = _truncate_text(content, max_chars=params.max_chars)
    return ReadPageOutput(
        url=final_url,
        title=title,
        content=content,
        content_type=content_type,
        char_count=len(content),
        truncated=truncated,
    )


class _FallbackEligibleHTTPError(Exception):
    """Internal signal for HTTP blocks (e.g. 403/429) that may succeed via DDGS.extract()."""


def _try_ddgs_extract(
    url: str,
    *,
    timeout: float,
    max_chars: int,
    title: str | None = None,
) -> ReadPageOutput | None:
    try:
        extracted = DDGS(timeout=max(1, int(timeout))).extract(url, fmt="text_markdown")
    except Exception:
        return None

    raw_content = extracted.get("content") if isinstance(extracted, dict) else None
    if isinstance(raw_content, bytes):
        text = raw_content.decode("utf-8", errors="replace")
    else:
        text = str(raw_content or "")

    content = _normalize_whitespace(text)
    if not content:
        return None

    content, truncated = _truncate_text(content, max_chars=max_chars)
    final_url = str(extracted.get("url") or url) if isinstance(extracted, dict) else url
    return ReadPageOutput(
        url=final_url,
        title=title,
        content=content,
        content_type="text/markdown",
        char_count=len(content),
        truncated=truncated,
    )


def _fetch_url(
    url: str,
    *,
    headers: dict[str, str],
    timeout: float,
    max_bytes: int,
    client: httpx.Client | None,
) -> tuple[bytes, str, str, str | None]:
    owns_client = client is None
    http_client = client or httpx.Client(follow_redirects=True, timeout=timeout)
    try:
        with http_client.stream("GET", url, headers=headers) as response:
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

            raw_content_type = response.headers.get("content-type", "")
            normalized_ct = raw_content_type.split(";", 1)[0].strip().lower()
            return (
                b"".join(chunks),
                str(response.url),
                normalized_ct,
                response.encoding,
            )
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        message = f"HTTP {status_code} while fetching {url}."
        if status_code in _FALLBACK_STATUS_CODES:
            raise _FallbackEligibleHTTPError(message) from exc
        raise ToolExecutionError(message, tool_name="read_page") from exc
    except httpx.HTTPError as exc:
        raise ToolExecutionError(
            f"Request error while fetching {url}: {exc}",
            tool_name="read_page",
        ) from exc
    finally:
        if owns_client:
            http_client.close()


def _extract_html_content(
    html: str,
    *,
    url: str,
    include_links: bool,
) -> tuple[str | None, str]:
    soup = BeautifulSoup(html, "html.parser")
    title = _extract_title(soup)

    extracted = trafilatura.extract(
        html,
        url=url,
        output_format="markdown",
        include_links=include_links,
        include_tables=True,
        include_formatting=True,
    )
    if extracted and extracted.strip():
        return title, _normalize_whitespace(extracted)

    # Fallback to BeautifulSoup text extraction for minimal or boilerplate-heavy pages.
    for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
        tag.decompose()

    target = soup.find("main") or soup.find("article") or soup.body or soup
    raw_text = target.get_text(separator="\n")
    lines = [line.strip() for line in raw_text.splitlines()]
    non_empty = [line for line in lines if line]
    return title, _normalize_whitespace("\n".join(non_empty))


def _extract_title(soup: BeautifulSoup) -> str | None:
    if soup.title and soup.title.string:
        title = _MULTI_SPACE_RE.sub(" ", soup.title.string).strip()
        if title:
            return title

    h1 = soup.find("h1")
    if h1:
        text = _MULTI_SPACE_RE.sub(" ", h1.get_text(" ", strip=True)).strip()
        if text:
            return text

    return None


def _looks_like_html(text: str) -> bool:
    sample = text.lstrip()[:200].lower()
    return sample.startswith(("<!doctype html", "<html", "<head", "<body"))


def _format_json(text: str) -> str:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return _normalize_whitespace(text)
    return json.dumps(parsed, indent=2, ensure_ascii=False)


def _normalize_whitespace(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = "\n".join(line.rstrip() for line in normalized.splitlines())
    normalized = _MULTI_NEWLINE_RE.sub("\n\n", normalized)
    return normalized.strip()


def _truncate_text(text: str, *, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False

    cut = text[:max_chars]
    # Prefer cutting at a newline or whitespace boundary if it keeps most of the budget.
    for sep in ("\n\n", "\n", " "):
        idx = cut.rfind(sep)
        if idx > int(max_chars * 0.8):
            cut = cut[:idx]
            break

    return cut.rstrip(), True


def create_read_page_tool(
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    user_agent: str = DEFAULT_USER_AGENT,
    client: httpx.Client | None = None,
    ddgs_fallback: bool | None = None,
) -> Tool[ReadPageInput, ReadPageOutput]:
    """Create a configured `read_page` Tool instance."""

    def _handler(params: ReadPageInput) -> ReadPageOutput:
        return _execute_read_page(
            params,
            timeout=timeout,
            max_bytes=max_bytes,
            user_agent=user_agent,
            client=client,
            ddgs_fallback=ddgs_fallback,
        )

    return Tool(
        name="read_page",
        description=READ_PAGE_DESCRIPTION,
        input_model=ReadPageInput,
        output_model=ReadPageOutput,
        handler=_handler,
        tags=("web", "fetch"),
    )


read_page_tool = create_read_page_tool()
