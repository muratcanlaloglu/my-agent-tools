"""Pydantic input and output models for sandboxed filesystem tools."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


def _clean_rel_path(value: str, *, allow_empty: bool = False) -> str:
    stripped = value.strip()
    if not stripped:
        if allow_empty:
            return "."
        raise ValueError("path must not be empty.")
    return stripped


class ReadFileInput(BaseModel):
    """Input parameters for `read_file`."""

    path: str = Field(..., min_length=1, description="File path relative to the workspace root.")
    start_line: int = Field(default=1, ge=1, description="1-based starting line number.")
    end_line: int | None = Field(
        default=None,
        ge=1,
        description="Optional 1-based inclusive ending line number.",
    )
    max_chars: int = Field(
        default=20_000,
        ge=200,
        le=100_000,
        description="Maximum number of characters to return.",
    )

    @field_validator("path")
    @classmethod
    def _strip_path(cls, value: str) -> str:
        return _clean_rel_path(value)


class ReadFileOutput(BaseModel):
    """Structured output returned by `read_file`."""

    path: str = Field(description="Workspace-relative file path.")
    content: str = Field(description="File content for the requested line range.")
    start_line: int = Field(description="1-based starting line returned.")
    end_line: int = Field(description="1-based ending line returned.")
    total_lines: int = Field(description="Total line count of the file.")
    truncated: bool = Field(
        default=False,
        description="True if content was truncated to max_chars.",
    )

    def to_markdown(self) -> str:
        """Render the file contents with line range header."""
        header = (
            f"File: {self.path} (lines {self.start_line}-{self.end_line} of {self.total_lines})"
        )
        if self.truncated:
            header += " [truncated]"
        return f"{header}\n```\n{self.content}\n```"


class WriteFileInput(BaseModel):
    """Input parameters for `write_file`."""

    path: str = Field(..., min_length=1, description="File path relative to the workspace root.")
    content: str = Field(..., description="UTF-8 text content to write.")
    overwrite: bool = Field(
        default=False,
        description="Set true to overwrite an existing file; false refuses overwriting.",
    )

    @field_validator("path")
    @classmethod
    def _strip_path(cls, value: str) -> str:
        return _clean_rel_path(value)


class WriteFileOutput(BaseModel):
    """Structured output returned by `write_file`."""

    path: str = Field(description="Workspace-relative file path.")
    bytes_written: int = Field(description="Number of UTF-8 bytes written.")
    created: bool = Field(description="True if a new file was created; false if overwritten.")

    def to_markdown(self) -> str:
        """Render write confirmation."""
        action = "Created" if self.created else "Updated"
        return f"{action} {self.path} ({self.bytes_written} bytes)."


class EditFileInput(BaseModel):
    """Input parameters for `edit_file`."""

    path: str = Field(..., min_length=1, description="File path relative to the workspace root.")
    old_text: str = Field(..., min_length=1, description="Exact text snippet to find and replace.")
    new_text: str = Field(..., description="Replacement text (can be empty to delete).")
    replace_all: bool = Field(
        default=False,
        description="Replace every occurrence if true; require a unique match if false.",
    )

    @field_validator("path")
    @classmethod
    def _strip_path(cls, value: str) -> str:
        return _clean_rel_path(value)


class EditFileOutput(BaseModel):
    """Structured output returned by `edit_file`."""

    path: str = Field(description="Workspace-relative file path.")
    replacements: int = Field(description="Number of replacements made.")

    def to_markdown(self) -> str:
        """Render edit confirmation."""
        return f"Edited {self.path} ({self.replacements} replacement(s))."


class ListDirInput(BaseModel):
    """Input parameters for `list_dir`."""

    path: str = Field(
        default=".",
        description="Directory path relative to the workspace root (defaults to '.').",
    )
    recursive: bool = Field(default=False, description="List entries recursively if true.")
    max_entries: int = Field(
        default=100,
        ge=1,
        le=500,
        description="Maximum number of entries to return.",
    )

    @field_validator("path")
    @classmethod
    def _strip_path(cls, value: str) -> str:
        return _clean_rel_path(value, allow_empty=True)


class DirEntry(BaseModel):
    """A single file or directory entry."""

    name: str = Field(description="Base name of the file or directory.")
    path: str = Field(description="Workspace-relative POSIX path.")
    kind: Literal["file", "dir"] = Field(description="Entry type.")
    size_bytes: int | None = Field(default=None, description="File size in bytes, if file.")


class ListDirOutput(BaseModel):
    """Structured output returned by `list_dir`."""

    path: str = Field(description="Listed directory path.")
    entries: list[DirEntry] = Field(default_factory=list, description="Directory entries.")
    total_entries: int = Field(description="Number of returned entries.")
    truncated: bool = Field(
        default=False,
        description="True if more entries existed than max_entries.",
    )

    def to_markdown(self) -> str:
        """Render directory entries as a Markdown list."""
        if not self.entries:
            return f"Directory '{self.path}' is empty."
        lines = [f"Entries in '{self.path}':"]
        for entry in self.entries:
            if entry.kind == "dir":
                lines.append(f"- {entry.path}/")
            else:
                size = f" ({entry.size_bytes} B)" if entry.size_bytes is not None else ""
                lines.append(f"- {entry.path}{size}")
        if self.truncated:
            lines.append("... (truncated)")
        return "\n".join(lines)


class SearchFilesInput(BaseModel):
    """Input parameters for `search_files`."""

    query: str | None = Field(
        default=None,
        description="Optional text or regex pattern to search inside file contents.",
    )
    glob: str = Field(
        default="*",
        description="Filename glob pattern (e.g. '*.py', '*.md', '*').",
    )
    path: str = Field(
        default=".",
        description="Subdirectory relative to the workspace root.",
    )
    regex: bool = Field(default=False, description="Interpret query as a regular expression.")
    case_sensitive: bool = Field(
        default=False,
        description="Perform case-sensitive content search.",
    )
    max_results: int = Field(
        default=50,
        ge=1,
        le=200,
        description="Maximum number of matches to return.",
    )

    @field_validator("path")
    @classmethod
    def _strip_path(cls, value: str) -> str:
        return _clean_rel_path(value, allow_empty=True)


class FileSearchMatch(BaseModel):
    """A single file or content match."""

    path: str = Field(description="Workspace-relative POSIX file path.")
    line_number: int | None = Field(
        default=None,
        description="1-based matching line number (when searching content).",
    )
    line: str | None = Field(
        default=None,
        description="Matching line snippet (when searching content).",
    )


class SearchFilesOutput(BaseModel):
    """Structured output returned by `search_files`."""

    path: str = Field(description="Searched root subdirectory.")
    glob: str = Field(description="Applied filename glob filter.")
    query: str | None = Field(default=None, description="Content search query, if provided.")
    matches: list[FileSearchMatch] = Field(default_factory=list, description="Search matches.")
    total_matches: int = Field(description="Number of returned matches.")
    truncated: bool = Field(default=False, description="True if results hit max_results.")

    def to_markdown(self) -> str:
        """Render matches as a compact list."""
        if not self.matches:
            return "No matches found."
        lines: list[str] = []
        for match in self.matches:
            if match.line_number is not None and match.line is not None:
                lines.append(f"- {match.path}:{match.line_number}: {match.line}")
            else:
                lines.append(f"- {match.path}")
        if self.truncated:
            lines.append("... (truncated)")
        return "\n".join(lines)
