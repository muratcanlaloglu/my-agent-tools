"""Pydantic input and output models for document tools."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class ReadPdfInput(BaseModel):
    """Input parameters for `read_pdf`."""

    source: str = Field(
        ...,
        min_length=1,
        description=(
            "HTTP/HTTPS URL of a PDF document, or a workspace-relative file path "
            "when local file access is configured."
        ),
    )
    start_page: int = Field(
        default=1,
        ge=1,
        description="1-based starting page number.",
    )
    end_page: int | None = Field(
        default=None,
        ge=1,
        description="Optional 1-based inclusive ending page number.",
    )
    max_chars: int = Field(
        default=20_000,
        ge=500,
        le=100_000,
        description="Maximum number of characters to return.",
    )

    @field_validator("source")
    @classmethod
    def _strip_source(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("source must not be empty.")
        return stripped


class ReadPdfOutput(BaseModel):
    """Structured output returned by `read_pdf`."""

    source: str = Field(description="Resolved URL or workspace-relative path of the PDF.")
    title: str | None = Field(default=None, description="PDF document title metadata, if present.")
    author: str | None = Field(default=None, description="PDF author metadata, if present.")
    start_page: int = Field(description="1-based first extracted page.")
    end_page: int = Field(description="1-based last extracted page.")
    total_pages: int = Field(description="Total number of pages in the PDF.")
    content: str = Field(description="Extracted text organized by page.")
    char_count: int = Field(description="Character length of the returned content.")
    truncated: bool = Field(
        default=False,
        description="True if extracted text was truncated to max_chars.",
    )

    def to_markdown(self) -> str:
        """Render extracted PDF content with metadata header."""
        heading = f"# {self.title}" if self.title else "# PDF Document"
        lines = [
            heading,
            f"Source: {self.source}",
            f"Pages: {self.start_page}-{self.end_page} of {self.total_pages}",
        ]
        if self.author:
            lines.append(f"Author: {self.author}")
        if self.truncated:
            lines.append(f"Note: Content truncated to {self.char_count} characters.")
        return "\n".join(lines) + "\n\n" + self.content
