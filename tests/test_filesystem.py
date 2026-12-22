"""Unit tests for sandboxed filesystem tools."""

from __future__ import annotations

from pathlib import Path

import pytest

from my_agent_tools import (
    ToolExecutionError,
    ToolRegistry,
    create_filesystem_tools,
    edit_file,
    list_dir,
    read_file,
    search_files,
    write_file,
)


def test_write_read_edit_list_and_search_files(tmp_path: Path) -> None:
    created = write_file("notes/todo.txt", "line 1\nline 2\nline 3\n", root_dir=tmp_path)
    assert created.created is True
    assert created.path == "notes/todo.txt"
    assert created.bytes_written > 0

    # Refuses overwrite by default
    with pytest.raises(ToolExecutionError, match="already exists"):
        write_file("notes/todo.txt", "new", root_dir=tmp_path)

    updated = write_file(
        "notes/todo.txt",
        "alpha\nbeta\ngamma\n",
        root_dir=tmp_path,
        overwrite=True,
    )
    assert updated.created is False

    partial = read_file("notes/todo.txt", root_dir=tmp_path, start_line=2, end_line=3)
    assert partial.content == "beta\ngamma"
    assert partial.total_lines == 3
    assert "lines 2-3 of 3" in partial.to_markdown()

    edited = edit_file("notes/todo.txt", "beta", "BETA", root_dir=tmp_path)
    assert edited.replacements == 1
    assert "BETA" in read_file("notes/todo.txt", root_dir=tmp_path).content

    write_file("src/app.py", "def hello():\n    return 'beta'\n", root_dir=tmp_path)

    top = list_dir(".", root_dir=tmp_path)
    assert [e.name for e in top.entries] == ["notes", "src"]
    assert all(e.kind == "dir" for e in top.entries)

    rec = list_dir(".", root_dir=tmp_path, recursive=True)
    assert "src/app.py" in [e.path for e in rec.entries]

    by_glob = search_files(root_dir=tmp_path, glob="*.py")
    assert [m.path for m in by_glob.matches] == ["src/app.py"]

    by_content = search_files(root_dir=tmp_path, query="beta")
    assert len(by_content.matches) == 2

    by_regex = search_files(root_dir=tmp_path, query=r"def\s+hello", glob="*.py", regex=True)
    assert len(by_regex.matches) == 1
    assert by_regex.matches[0].line_number == 1


def test_filesystem_blocks_traversal_absolute_and_symlink_escapes(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("top-secret", encoding="utf-8")

    with pytest.raises(ToolExecutionError, match="outside"):
        read_file("../secret.txt", root_dir=workspace)

    with pytest.raises(ToolExecutionError, match="Absolute paths"):
        read_file(str(outside), root_dir=workspace)

    symlink = workspace / "link.txt"
    symlink.symlink_to(outside)
    with pytest.raises(ToolExecutionError, match="outside"):
        read_file("link.txt", root_dir=workspace)


def test_filesystem_edit_ambiguity_and_binary_rejection(tmp_path: Path) -> None:
    write_file("dup.txt", "foo\nfoo\n", root_dir=tmp_path)
    with pytest.raises(ToolExecutionError, match="matched 2 times"):
        edit_file("dup.txt", "foo", "bar", root_dir=tmp_path)

    edited = edit_file("dup.txt", "foo", "bar", root_dir=tmp_path, replace_all=True)
    assert edited.replacements == 2

    (tmp_path / "bin.dat").write_bytes(b"\x00\x01\x02\x03")
    with pytest.raises(ToolExecutionError, match="binary"):
        read_file("bin.dat", root_dir=tmp_path)


def test_create_filesystem_tools_registry_integration(tmp_path: Path) -> None:
    ro_registry = ToolRegistry(create_filesystem_tools(tmp_path, allow_write=False))
    assert set(ro_registry.names()) == {"read_file", "list_dir", "search_files"}

    rw_registry = ToolRegistry(create_filesystem_tools(tmp_path, allow_write=True))
    assert set(rw_registry.names()) == {
        "read_file",
        "write_file",
        "edit_file",
        "list_dir",
        "search_files",
    }

    rw_registry.execute("write_file", '{"path": "hello.txt", "content": "world"}')
    out = rw_registry.execute("read_file", {"path": "hello.txt"})
    assert out.content == "world"
