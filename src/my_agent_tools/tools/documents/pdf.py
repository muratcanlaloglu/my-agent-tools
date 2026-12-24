"""PDF text extraction tool supporting HTTP/HTTPS URLs and sandboxed local files."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.documents.models import ReadPdfInput, ReadPdfOutput

READ_PDF_DESCRIPTION = (
    "Extract readable text and metadata from a PDF document (URL or workspace file) "
    "with optional page range (start_page, end_page) and character limit."
)

DEFAULT_TIMEOUT = 20.0
DEFAULT_MAX_BYTES = 20_000_000
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


@dataclass(frozen=True, slots=True)
class PdfExtraction:
    """Internal result of parsing PDF bytes with pypdf."""

    title: str | None
    author: str | None
    start_page: int
    end_page: int
    total_pages: int
    content: str
    truncated: bool


def extract_pdf_bytes(
    data: bytes,
    *,
    start_page: int = 1,
    end_page: int | None = None,
    max_chars: int = 20_000,
    tool_name: str = "read_pdf",
) -> PdfExtraction:
    """Extract page-indexed text and metadata from raw PDF bytes."""
    try:
        reader = PdfReader(io.BytesIO(data))
    except (PdfReadError, Exception) as exc:
        raise ToolExecutionError(
            f"Failed to parse PDF document: {exc}",
            tool_name=tool_name,
        ) from exc

    if reader.is_encrypted:
        try:
            if reader.decrypt("") == 0:
                raise ToolExecutionError(
                    "PDF document is password-protected and cannot be read.",
                    tool_name=tool_name,
                )
        except ToolExecutionError:
            raise
        except Exception as exc:
            raise ToolExecutionError(
                f"PDF document is encrypted and could not be decrypted: {exc}",
                tool_name=tool_name,
            ) from exc

    total_pages = len(reader.pages)
    if total_pages == 0:
        raise ToolExecutionError("PDF document contains no pages.", tool_name=tool_name)

    if end_page is not None and end_page < start_page:
        raise ToolExecutionError(
            f"end_page ({end_page}) must be >= start_page ({start_page}).",
            tool_name=tool_name,
        )

    if start_page > total_pages:
        raise ToolExecutionError(
            f"start_page ({start_page}) exceeds total page count ({total_pages}).",
            tool_name=tool_name,
        )

    actual_end = min(end_page, total_pages) if end_page is not None else total_pages
    metadata = reader.metadata
    title = _clean_meta(getattr(metadata, "title", None)) if metadata else None
    author = _clean_meta(getattr(metadata, "author", None)) if metadata else None

    page_blocks: list[str] = []
    for page_num in range(start_page, actual_end + 1):
        raw_text = reader.pages[page_num - 1].extract_text() or ""
        cleaned = _normalize_text(raw_text)
        if cleaned:
            page_blocks.append(f"## Page {page_num}\n{cleaned}")

    combined = "\n\n".join(page_blocks).strip()
    if not combined:
        raise ToolExecutionError(
            "No extractable text found in the requested PDF pages (document may be scanned).",
            tool_name=tool_name,
        )

    content, truncated = _truncate_text(combined, max_chars=max_chars)
    return PdfExtraction(
        title=title,
        author=author,
        start_page=start_page,
        end_page=actual_end,
        total_pages=total_pages,
        content=content,
        truncated=truncated,
    )


def read_pdf(
    source: str,
    *,
    start_page: int = 1,
    end_page: int | None = None,
    max_chars: int = 20_000,
    root_dir: str | Path | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    client: httpx.Client | None = None,
) -> ReadPdfOutput:
    """Read text from a PDF URL or a sandboxed local file inside `root_dir`."""
    params = ReadPdfInput(
        source=source,
        start_page=start_page,
        end_page=end_page,
        max_chars=max_chars,
    )
    return _execute_read_pdf(
        params,
        root_dir=root_dir,
        timeout=timeout,
        max_bytes=max_bytes,
        client=client,
    )


def _execute_read_pdf(
    params: ReadPdfInput,
    *,
    root_dir: str | Path | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    client: httpx.Client | None = None,
) -> ReadPdfOutput:
    if _is_http_url(params.source):
        raw_bytes, resolved_source = _fetch_pdf_url(
            params.source,
            timeout=timeout,
            max_bytes=max_bytes,
            client=client,
        )
    else:
        raw_bytes, resolved_source = _read_local_pdf(
            params.source,
            root_dir=root_dir,
            max_bytes=max_bytes,
        )

    extracted = extract_pdf_bytes(
        raw_bytes,
        start_page=params.start_page,
        end_page=params.end_page,
        max_chars=params.max_chars,
        tool_name="read_pdf",
    )
    return ReadPdfOutput(
        source=resolved_source,
        title=extracted.title,
        author=extracted.author,
        start_page=extracted.start_page,
        end_page=extracted.end_page,
        total_pages=extracted.total_pages,
        content=extracted.content,
        char_count=len(extracted.content),
        truncated=extracted.truncated,
    )


def _is_http_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _fetch_pdf_url(
    url: str,
    *,
    timeout: float,
    max_bytes: int,
    client: httpx.Client | None,
) -> tuple[bytes, str]:
    owns_client = client is None
    http_client = client or httpx.Client(follow_redirects=True, timeout=timeout)
    try:
        with http_client.stream(
            "GET",
            url,
            headers={
                "User-Agent": "my-agent-tools/0.1",
                "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8",
            },
        ) as response:
            response.raise_for_status()
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise ToolExecutionError(
                        f"PDF at {url} exceeds maximum allowed size ({max_bytes} bytes).",
                        tool_name="read_pdf",
                    )
                chunks.append(chunk)
            return b"".join(chunks), str(response.url)
    except ToolExecutionError:
        raise
    except httpx.HTTPStatusError as exc:
        raise ToolExecutionError(
            f"HTTP {exc.response.status_code} while fetching PDF {url}.",
            tool_name="read_pdf",
        ) from exc
    except httpx.HTTPError as exc:
        raise ToolExecutionError(
            f"Request error while fetching PDF {url}: {exc}",
            tool_name="read_pdf",
        ) from exc
    finally:
        if owns_client:
            http_client.close()


def _read_local_pdf(
    rel_path: str,
    *,
    root_dir: str | Path | None,
    max_bytes: int,
) -> tuple[bytes, str]:
    if root_dir is None:
        raise ToolExecutionError(
            "Local PDF files require `root_dir` to be configured. "
            "Pass an http:// or https:// URL, or use create_read_pdf_tool(root_dir=...).",
            tool_name="read_pdf",
        )

    candidate = Path(rel_path)
    if candidate.is_absolute():
        raise ToolExecutionError(
            f"Absolute paths are not allowed: {rel_path!r}. Use a path relative to root_dir.",
            tool_name="read_pdf",
        )

    root = Path(root_dir).resolve()
    target = (root / candidate).resolve()
    if not target.is_relative_to(root):
        raise ToolExecutionError(
            f"Access denied: {rel_path!r} resolves outside the allowed root directory.",
            tool_name="read_pdf",
        )
    if not target.exists() or not target.is_file():
        raise ToolExecutionError(f"PDF file not found: {rel_path}", tool_name="read_pdf")

    size = target.stat().st_size
    if size > max_bytes:
        raise ToolExecutionError(
            f"PDF file {rel_path} ({size} bytes) exceeds max size ({max_bytes} bytes).",
            tool_name="read_pdf",
        )

    return target.read_bytes(), target.relative_to(root).as_posix()


def _clean_meta(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_text(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = "\n".join(line.rstrip() for line in normalized.splitlines())
    normalized = _MULTI_NEWLINE_RE.sub("\n\n", normalized)
    return normalized.strip()


def _truncate_text(text: str, *, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    cut = text[:max_chars]
    for sep in ("\n\n", "\n", " "):
        idx = cut.rfind(sep)
        if idx > int(max_chars * 0.8):
            cut = cut[:idx]
            break
    return cut.rstrip(), True


def create_read_pdf_tool(
    *,
    root_dir: str | Path | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    client: httpx.Client | None = None,
) -> Tool[ReadPdfInput, ReadPdfOutput]:
    """Create a configured `read_pdf` Tool instance."""

    def _handler(params: ReadPdfInput) -> ReadPdfOutput:
        return _execute_read_pdf(
            params,
            root_dir=root_dir,
            timeout=timeout,
            max_bytes=max_bytes,
            client=client,
        )

    return Tool(
        name="read_pdf",
        description=READ_PDF_DESCRIPTION,
        input_model=ReadPdfInput,
        output_model=ReadPdfOutput,
        handler=_handler,
        tags=("documents", "pdf"),
    )


read_pdf_tool = create_read_pdf_tool()
