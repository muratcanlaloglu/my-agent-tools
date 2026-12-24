"""Unit tests for `read_pdf` tool."""

from __future__ import annotations

import io
from pathlib import Path

import httpx
import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from my_agent_tools import (
    ToolExecutionError,
    create_read_pdf_tool,
    read_pdf,
    read_pdf_tool,
)


def _make_sample_pdf(
    pages: list[str],
    *,
    title: str | None = None,
    author: str | None = None,
) -> bytes:
    """Build a valid multi-page PDF with real extractable text using pypdf."""
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)

    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
        )

    metadata: dict[str, str] = {}
    if title:
        metadata["/Title"] = title
    if author:
        metadata["/Author"] = author
    if metadata:
        writer.add_metadata(metadata)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_read_pdf_from_url_with_page_range_and_metadata() -> None:
    pdf_bytes = _make_sample_pdf(
        ["Intro on page one", "Details on page two", "Summary on page three"],
        title="Agent Report",
        author="Ada Lovelace",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=pdf_bytes,
            headers={"content-type": "application/pdf"},
            request=request,
        )

    with _mock_client(handler) as client:
        output = read_pdf(
            "https://example.com/report.pdf",
            start_page=2,
            end_page=3,
            client=client,
        )

    assert output.source == "https://example.com/report.pdf"
    assert output.title == "Agent Report"
    assert output.author == "Ada Lovelace"
    assert output.total_pages == 3
    assert output.start_page == 2
    assert output.end_page == 3
    assert "Details on page two" in output.content
    assert "Summary on page three" in output.content
    assert "Intro on page one" not in output.content
    assert "# Agent Report" in output.to_markdown()


def test_read_pdf_local_file_sandboxed_and_blocks_escapes(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    pdf_bytes = _make_sample_pdf(["Local PDF hello"])
    (workspace / "doc.pdf").write_bytes(pdf_bytes)
    (tmp_path / "secret.pdf").write_bytes(pdf_bytes)

    # Default tool without root_dir refuses local files
    with pytest.raises(ToolExecutionError, match="root_dir"):
        read_pdf_tool.run({"source": "doc.pdf"})

    tool = create_read_pdf_tool(root_dir=workspace)
    output = tool.run({"source": "doc.pdf"})
    assert output.source == "doc.pdf"
    assert "Local PDF hello" in output.content

    with pytest.raises(ToolExecutionError, match="outside"):
        tool.run({"source": "../secret.pdf"})

    with pytest.raises(ToolExecutionError, match="Absolute paths"):
        tool.run({"source": str(tmp_path / "secret.pdf")})


def test_read_pdf_errors_and_truncation() -> None:
    pdf_bytes = _make_sample_pdf(["word " * 200])

    def ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=pdf_bytes, request=request)

    def bad_pdf_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not a pdf", request=request)

    with _mock_client(ok_handler) as client:
        out = read_pdf("https://example.com/big.pdf", max_chars=500, client=client)
        assert out.truncated is True
        assert out.char_count <= 500

        with pytest.raises(ToolExecutionError, match="exceeds total page count"):
            read_pdf("https://example.com/big.pdf", start_page=5, client=client)

    with (
        _mock_client(bad_pdf_handler) as client,
        pytest.raises(ToolExecutionError, match="Failed to parse PDF"),
    ):
        read_pdf("https://example.com/broken.pdf", client=client)
