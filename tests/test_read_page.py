"""Unit tests for the `read_page` tool."""

from __future__ import annotations

from unittest.mock import patch

import httpx
import pytest

from my_agent_tools import (
    ToolExecutionError,
    ToolValidationError,
    create_read_page_tool,
    read_page,
    read_page_tool,
)


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_read_page_extracts_html_article_and_title() -> None:
    html = """
    <!doctype html>
    <html>
      <head><title>Agent Tools Guide</title></head>
      <body>
        <nav>Home | About | Contact</nav>
        <main>
          <article>
            <h1>Agent Tools Guide</h1>
            <p>
              Building reliable tools for AI agents requires clean schemas and predictable outputs.
            </p>
            <p>
              Always constrain payload sizes so responses fit comfortably inside context windows.
            </p>
          </article>
        </main>
        <footer>Copyright 2026</footer>
      </body>
    </html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=html,
            headers={"content-type": "text/html; charset=utf-8"},
            request=request,
        )

    with _mock_client(handler) as client:
        output = read_page("https://example.com/guide", client=client)

    assert output.url == "https://example.com/guide"
    assert output.title == "Agent Tools Guide"
    assert output.content_type == "text/html"
    assert "reliable tools for AI agents" in output.content
    assert output.truncated is False
    assert output.char_count == len(output.content)
    assert "# Agent Tools Guide" in output.to_markdown()


def test_read_page_falls_back_to_bs4_for_minimal_html() -> None:
    html = (
        "<html><head><title>Short</title></head>"
        "<body><script>x=1</script><p>Hello world.</p></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=html,
            headers={"content-type": "text/html"},
            request=request,
        )

    with _mock_client(handler) as client:
        output = read_page("https://example.com/short", client=client)

    assert output.title == "Short"
    assert "Hello world." in output.content
    assert "x=1" not in output.content


def test_read_page_handles_json_and_plain_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/data.json":
            return httpx.Response(
                200,
                text='{"name":"my-agent-tools","version":"0.1.0"}',
                headers={"content-type": "application/json"},
                request=request,
            )
        return httpx.Response(
            200,
            text="Line 1\n\n\n\nLine 2\n",
            headers={"content-type": "text/plain; charset=utf-8"},
            request=request,
        )

    with _mock_client(handler) as client:
        json_out = read_page("https://example.com/data.json", client=client)
        txt_out = read_page("https://example.com/notes.txt", client=client)

    assert '"name": "my-agent-tools"' in json_out.content
    assert json_out.content_type == "application/json"
    assert txt_out.content == "Line 1\n\nLine 2"
    assert txt_out.content_type == "text/plain"


def test_read_page_truncates_long_content() -> None:
    long_text = " ".join(["word"] * 500)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=long_text,
            headers={"content-type": "text/plain"},
            request=request,
        )

    with _mock_client(handler) as client:
        tool = create_read_page_tool(client=client)
        output = tool.run({"url": "https://example.com/long", "max_chars": 500})

    assert output.truncated is True
    assert output.char_count <= 500
    assert "Content truncated" in output.to_markdown()


def test_read_page_rejects_unsupported_content_type_and_http_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/image.png":
            return httpx.Response(
                200,
                content=b"\x89PNG\r\n",
                headers={"content-type": "image/png"},
                request=request,
            )
        return httpx.Response(404, text="Not Found", request=request)

    with _mock_client(handler) as client:
        with pytest.raises(ToolExecutionError, match="Unsupported content type"):
            read_page("https://example.com/image.png", client=client)

        with pytest.raises(ToolExecutionError, match="HTTP 404"):
            read_page("https://example.com/missing", client=client)


def test_read_page_extracts_pdf_url() -> None:
    import io

    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    font_ref = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
    )
    page = writer.add_blank_page(width=612, height=792)
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 72 720 Td (PDF content via read_page) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )
    writer.add_metadata({"/Title": "Linked PDF"})
    buf = io.BytesIO()
    writer.write(buf)
    pdf_bytes = buf.getvalue()

    def pdf_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=pdf_bytes,
            headers={"content-type": "application/pdf"},
            request=request,
        )

    with _mock_client(pdf_handler) as client:
        output = read_page("https://example.com/paper.pdf", client=client)

    assert output.content_type == "application/pdf"
    assert output.title == "Linked PDF"
    assert "PDF content via read_page" in output.content


def test_read_page_falls_back_to_ddgs_extract_on_http_403() -> None:
    def blocked_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="Forbidden", request=request)

    class _FakeDDGS:
        def extract(self, url: str, fmt: str = "text_markdown") -> dict[str, str]:
            assert fmt == "text_markdown"
            return {"url": url, "content": "# Extracted via DDGS\n\nRecovered article body."}

    with (
        _mock_client(blocked_handler) as client,
        patch("my_agent_tools.tools.web.read_page.DDGS", return_value=_FakeDDGS()),
    ):
        output = read_page("https://protected.example.com/post", client=client, ddgs_fallback=True)

    assert output.url == "https://protected.example.com/post"
    assert output.content_type == "text/markdown"
    assert "Recovered article body." in output.content


def test_read_page_rejects_non_http_urls() -> None:
    with pytest.raises(ToolValidationError):
        read_page_tool.run({"url": "file:///etc/passwd"})

    with pytest.raises(ToolValidationError):
        read_page_tool.run({"url": "ftp://example.com/file"})

    with pytest.raises(ToolValidationError):
        read_page_tool.run({"url": "not-a-url"})
