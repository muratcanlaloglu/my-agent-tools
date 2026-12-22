"""Sandboxed filesystem tools scoped to a configured `root_dir`."""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path
from typing import Any

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.filesystem.models import (
    DirEntry,
    EditFileInput,
    EditFileOutput,
    FileSearchMatch,
    ListDirInput,
    ListDirOutput,
    ReadFileInput,
    ReadFileOutput,
    SearchFilesInput,
    SearchFilesOutput,
    WriteFileInput,
    WriteFileOutput,
)

DEFAULT_MAX_READ_BYTES = 1_000_000
DEFAULT_IGNORED_DIRS = frozenset({".git", "__pycache__", ".venv", "node_modules", ".mypy_cache"})


def _resolve_safe_path(root_dir: str | Path, rel_path: str, *, tool_name: str) -> tuple[Path, Path]:
    """Resolve `rel_path` strictly inside `root_dir`, rejecting traversal or symlink escapes."""
    root = Path(root_dir).resolve()
    candidate = Path(rel_path)
    if candidate.is_absolute():
        raise ToolExecutionError(
            f"Absolute paths are not allowed: {rel_path!r}. Use a path relative to workspace root.",
            tool_name=tool_name,
        )

    target = (root / candidate).resolve()
    if not target.is_relative_to(root):
        raise ToolExecutionError(
            f"Access denied: {rel_path!r} resolves outside the allowed root directory.",
            tool_name=tool_name,
        )
    return root, target


def _relative_posix(target: Path, root: Path) -> str:
    rel = target.relative_to(root).as_posix()
    return rel or "."


def read_file(
    path: str,
    *,
    root_dir: str | Path,
    start_line: int = 1,
    end_line: int | None = None,
    max_chars: int = 20_000,
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
) -> ReadFileOutput:
    """Read a UTF-8 text file inside `root_dir` with line-range and size limits."""
    params = ReadFileInput(
        path=path,
        start_line=start_line,
        end_line=end_line,
        max_chars=max_chars,
    )
    return _execute_read_file(params, root_dir=root_dir, max_read_bytes=max_read_bytes)


def _execute_read_file(
    params: ReadFileInput,
    *,
    root_dir: str | Path,
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
) -> ReadFileOutput:
    root, target = _resolve_safe_path(root_dir, params.path, tool_name="read_file")
    if not target.exists():
        raise ToolExecutionError(f"File not found: {params.path}", tool_name="read_file")
    if not target.is_file():
        raise ToolExecutionError(f"Path is not a file: {params.path}", tool_name="read_file")

    file_size = target.stat().st_size
    if file_size > max_read_bytes:
        raise ToolExecutionError(
            f"File {params.path} ({file_size} bytes) exceeds max size ({max_read_bytes} bytes).",
            tool_name="read_file",
        )

    raw = target.read_bytes()
    if b"\x00" in raw[:8192]:
        raise ToolExecutionError(
            f"File {params.path} appears to be binary and cannot be read as text.",
            tool_name="read_file",
        )

    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    total_lines = len(lines)

    if total_lines == 0:
        return ReadFileOutput(
            path=_relative_posix(target, root),
            content="",
            start_line=1,
            end_line=0,
            total_lines=0,
            truncated=False,
        )

    if params.end_line is not None and params.end_line < params.start_line:
        raise ToolExecutionError(
            f"end_line ({params.end_line}) must be >= start_line ({params.start_line}).",
            tool_name="read_file",
        )

    start_idx = params.start_line - 1
    if start_idx >= total_lines:
        raise ToolExecutionError(
            f"start_line ({params.start_line}) exceeds file line count ({total_lines}).",
            tool_name="read_file",
        )

    end_idx = min(params.end_line, total_lines) if params.end_line is not None else total_lines
    selected = "\n".join(lines[start_idx:end_idx])
    truncated = False
    if len(selected) > params.max_chars:
        selected = selected[: params.max_chars]
        truncated = True

    return ReadFileOutput(
        path=_relative_posix(target, root),
        content=selected,
        start_line=params.start_line,
        end_line=end_idx,
        total_lines=total_lines,
        truncated=truncated,
    )


def write_file(
    path: str,
    content: str,
    *,
    root_dir: str | Path,
    overwrite: bool = False,
) -> WriteFileOutput:
    """Create or overwrite a UTF-8 text file inside `root_dir`."""
    params = WriteFileInput(path=path, content=content, overwrite=overwrite)
    return _execute_write_file(params, root_dir=root_dir)


def _execute_write_file(params: WriteFileInput, *, root_dir: str | Path) -> WriteFileOutput:
    root, target = _resolve_safe_path(root_dir, params.path, tool_name="write_file")
    existed = target.exists()
    if existed:
        if target.is_dir():
            raise ToolExecutionError(
                f"Cannot write to directory: {params.path}",
                tool_name="write_file",
            )
        if not params.overwrite:
            raise ToolExecutionError(
                f"File already exists: {params.path}. Set overwrite=True to replace it.",
                tool_name="write_file",
            )

    target.parent.mkdir(parents=True, exist_ok=True)
    data = params.content.encode("utf-8")
    target.write_bytes(data)

    return WriteFileOutput(
        path=_relative_posix(target, root),
        bytes_written=len(data),
        created=not existed,
    )


def edit_file(
    path: str,
    old_text: str,
    new_text: str,
    *,
    root_dir: str | Path,
    replace_all: bool = False,
) -> EditFileOutput:
    """Replace exact text in an existing UTF-8 file inside `root_dir`."""
    params = EditFileInput(
        path=path,
        old_text=old_text,
        new_text=new_text,
        replace_all=replace_all,
    )
    return _execute_edit_file(params, root_dir=root_dir)


def _execute_edit_file(params: EditFileInput, *, root_dir: str | Path) -> EditFileOutput:
    root, target = _resolve_safe_path(root_dir, params.path, tool_name="edit_file")
    if not target.exists() or not target.is_file():
        raise ToolExecutionError(f"File not found: {params.path}", tool_name="edit_file")

    content = target.read_text(encoding="utf-8")
    occurrences = content.count(params.old_text)
    if occurrences == 0:
        raise ToolExecutionError(
            f"Target text not found in {params.path}.",
            tool_name="edit_file",
        )
    if occurrences > 1 and not params.replace_all:
        raise ToolExecutionError(
            f"Target text matched {occurrences} times in {params.path}. "
            "Provide more surrounding context or set replace_all=True.",
            tool_name="edit_file",
        )

    if params.replace_all:
        updated = content.replace(params.old_text, params.new_text)
        count = occurrences
    else:
        updated = content.replace(params.old_text, params.new_text, 1)
        count = 1

    target.write_text(updated, encoding="utf-8")
    return EditFileOutput(path=_relative_posix(target, root), replacements=count)


def list_dir(
    path: str = ".",
    *,
    root_dir: str | Path,
    recursive: bool = False,
    max_entries: int = 100,
) -> ListDirOutput:
    """List files and directories inside `root_dir`."""
    params = ListDirInput(path=path, recursive=recursive, max_entries=max_entries)
    return _execute_list_dir(params, root_dir=root_dir)


def _execute_list_dir(params: ListDirInput, *, root_dir: str | Path) -> ListDirOutput:
    root, target = _resolve_safe_path(root_dir, params.path, tool_name="list_dir")
    if not target.exists():
        raise ToolExecutionError(f"Directory not found: {params.path}", tool_name="list_dir")
    if not target.is_dir():
        raise ToolExecutionError(f"Path is not a directory: {params.path}", tool_name="list_dir")

    entries: list[DirEntry] = []
    truncated = False

    if not params.recursive:
        children = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        for child in children:
            if len(entries) >= params.max_entries:
                truncated = True
                break
            entries.append(_to_dir_entry(child, root))
    else:
        for dirpath, dirnames, filenames in os.walk(target):
            dirnames[:] = sorted(
                d for d in dirnames if d not in DEFAULT_IGNORED_DIRS
            )
            current = Path(dirpath)
            for name in dirnames:
                if len(entries) >= params.max_entries:
                    truncated = True
                    break
                entries.append(_to_dir_entry(current / name, root))
            if truncated:
                break
            for name in sorted(filenames):
                if len(entries) >= params.max_entries:
                    truncated = True
                    break
                entries.append(_to_dir_entry(current / name, root))
            if truncated:
                break

    return ListDirOutput(
        path=_relative_posix(target, root),
        entries=entries,
        total_entries=len(entries),
        truncated=truncated,
    )


def _to_dir_entry(path: Path, root: Path) -> DirEntry:
    is_dir = path.is_dir()
    return DirEntry(
        name=path.name,
        path=_relative_posix(path, root),
        kind="dir" if is_dir else "file",
        size_bytes=None if is_dir else path.stat().st_size,
    )


def search_files(
    *,
    root_dir: str | Path,
    query: str | None = None,
    glob: str = "*",
    path: str = ".",
    regex: bool = False,
    case_sensitive: bool = False,
    max_results: int = 50,
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
) -> SearchFilesOutput:
    """Search files by filename glob and optionally by text/regex content inside `root_dir`."""
    params = SearchFilesInput(
        query=query,
        glob=glob,
        path=path,
        regex=regex,
        case_sensitive=case_sensitive,
        max_results=max_results,
    )
    return _execute_search_files(params, root_dir=root_dir, max_read_bytes=max_read_bytes)


def _execute_search_files(
    params: SearchFilesInput,
    *,
    root_dir: str | Path,
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
) -> SearchFilesOutput:
    root, target = _resolve_safe_path(root_dir, params.path, tool_name="search_files")
    if not target.exists() or not target.is_dir():
        raise ToolExecutionError(f"Directory not found: {params.path}", tool_name="search_files")

    compiled: re.Pattern[str] | None = None
    needle: str | None = None
    if params.query is not None and params.query != "":
        if params.regex:
            flags = 0 if params.case_sensitive else re.IGNORECASE
            try:
                compiled = re.compile(params.query, flags)
            except re.error as exc:
                raise ToolExecutionError(
                    f"Invalid regular expression {params.query!r}: {exc}",
                    tool_name="search_files",
                ) from exc
        else:
            needle = params.query if params.case_sensitive else params.query.lower()

    matches: list[FileSearchMatch] = []
    truncated = False

    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = sorted(d for d in dirnames if d not in DEFAULT_IGNORED_DIRS)
        current = Path(dirpath)
        for filename in sorted(filenames):
            file_path = current / filename
            rel_posix = _relative_posix(file_path, root)
            if not (
                fnmatch.fnmatch(filename, params.glob) or fnmatch.fnmatch(rel_posix, params.glob)
            ):
                continue

            if compiled is None and needle is None:
                if len(matches) >= params.max_results:
                    truncated = True
                    break
                matches.append(FileSearchMatch(path=rel_posix))
                continue

            if file_path.stat().st_size > max_read_bytes:
                continue
            raw = file_path.read_bytes()
            if b"\x00" in raw[:8192]:
                continue
            text = raw.decode("utf-8", errors="replace")

            for line_no, line in enumerate(text.splitlines(), start=1):
                matched = (
                    bool(compiled.search(line))
                    if compiled is not None
                    else (needle in (line if params.case_sensitive else line.lower()))
                )
                if matched:
                    if len(matches) >= params.max_results:
                        truncated = True
                        break
                    matches.append(
                        FileSearchMatch(
                            path=rel_posix,
                            line_number=line_no,
                            line=line.strip()[:300],
                        )
                    )
            if truncated:
                break
        if truncated:
            break

    return SearchFilesOutput(
        path=_relative_posix(target, root),
        glob=params.glob,
        query=params.query,
        matches=matches,
        total_matches=len(matches),
        truncated=truncated,
    )


def create_read_file_tool(
    root_dir: str | Path,
    *,
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
) -> Tool[ReadFileInput, ReadFileOutput]:
    """Create a `read_file` tool scoped to `root_dir`."""
    return Tool(
        name="read_file",
        description="Read a text file inside the workspace with optional line range.",
        input_model=ReadFileInput,
        output_model=ReadFileOutput,
        handler=lambda params: _execute_read_file(
            params, root_dir=root_dir, max_read_bytes=max_read_bytes
        ),
        tags=("filesystem", "read"),
    )


def create_write_file_tool(root_dir: str | Path) -> Tool[WriteFileInput, WriteFileOutput]:
    """Create a `write_file` tool scoped to `root_dir`."""
    return Tool(
        name="write_file",
        description="Create or overwrite a UTF-8 text file inside the workspace.",
        input_model=WriteFileInput,
        output_model=WriteFileOutput,
        handler=lambda params: _execute_write_file(params, root_dir=root_dir),
        tags=("filesystem", "write"),
    )


def create_edit_file_tool(root_dir: str | Path) -> Tool[EditFileInput, EditFileOutput]:
    """Create an `edit_file` tool scoped to `root_dir`."""
    return Tool(
        name="edit_file",
        description="Replace an exact text block in an existing file inside the workspace.",
        input_model=EditFileInput,
        output_model=EditFileOutput,
        handler=lambda params: _execute_edit_file(params, root_dir=root_dir),
        tags=("filesystem", "write"),
    )


def create_list_dir_tool(root_dir: str | Path) -> Tool[ListDirInput, ListDirOutput]:
    """Create a `list_dir` tool scoped to `root_dir`."""
    return Tool(
        name="list_dir",
        description="List files and subdirectories inside the workspace.",
        input_model=ListDirInput,
        output_model=ListDirOutput,
        handler=lambda params: _execute_list_dir(params, root_dir=root_dir),
        tags=("filesystem", "read"),
    )


def create_search_files_tool(
    root_dir: str | Path,
    *,
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
) -> Tool[SearchFilesInput, SearchFilesOutput]:
    """Create a `search_files` tool scoped to `root_dir`."""
    return Tool(
        name="search_files",
        description="Search workspace files by filename glob and/or text/regex content.",
        input_model=SearchFilesInput,
        output_model=SearchFilesOutput,
        handler=lambda params: _execute_search_files(
            params, root_dir=root_dir, max_read_bytes=max_read_bytes
        ),
        tags=("filesystem", "read", "search"),
    )


def create_filesystem_tools(
    root_dir: str | Path,
    *,
    allow_write: bool = True,
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
) -> list[Tool[Any, Any]]:
    """Create the complete set of sandboxed filesystem tools scoped to `root_dir`."""
    tools: list[Tool[Any, Any]] = [
        create_read_file_tool(root_dir, max_read_bytes=max_read_bytes),
        create_list_dir_tool(root_dir),
        create_search_files_tool(root_dir, max_read_bytes=max_read_bytes),
    ]
    if allow_write:
        tools.extend(
            [
                create_write_file_tool(root_dir),
                create_edit_file_tool(root_dir),
            ]
        )
    return tools
