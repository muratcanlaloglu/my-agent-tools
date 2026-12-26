"""Unit tests for SQLite todo / task tracking tools."""

from __future__ import annotations

from pathlib import Path

import pytest

from my_agent_tools import (
    TodoStore,
    ToolExecutionError,
    ToolRegistry,
    ToolValidationError,
    create_todo_tools,
)


def test_todo_lifecycle_and_filtering(tmp_path: Path) -> None:
    db_file = tmp_path / "todos.db"
    with TodoStore(db_file) as store:
        registry = ToolRegistry(create_todo_tools(store=store))
        assert set(registry.names()) == {
            "add_todo",
            "update_todo",
            "list_todos",
            "delete_todo",
        }

        t1 = registry.execute(
            "add_todo",
            {"title": "Write unit tests", "priority": "high", "notes": "Cover edge cases"},
        )
        t2 = registry.execute("add_todo", {"title": "Update README"})

        assert t1.todo.status == "pending"
        assert t1.todo.priority == "high"
        assert "- [ ] #1 Write unit tests (high)" in t1.to_markdown()

        updated = registry.execute(
            "update_todo",
            {"todo_id": t1.todo.id, "status": "done", "notes": "All 50+ tests pass"},
        )
        assert updated.todo.status == "done"
        assert "- [x] #1 Write unit tests (high)" in updated.to_markdown()

        active = registry.execute("list_todos", {"include_completed": False})
        assert [item.id for item in active.todos] == [t2.todo.id]

        done_only = registry.execute("list_todos", {"status": "done"})
        assert [item.id for item in done_only.todos] == [t1.todo.id]

        deleted = registry.execute("delete_todo", {"todo_id": t2.todo.id})
        assert deleted.deleted is True
        assert registry.execute("delete_todo", {"todo_id": 999}).deleted is False

    # Persists across reopen
    with TodoStore(db_file) as reopened:
        assert reopened.list().total_todos == 1


def test_todo_errors_and_validation() -> None:
    with TodoStore(":memory:") as store:
        registry = ToolRegistry(create_todo_tools(store=store))

        with pytest.raises(ToolValidationError):
            registry.execute("add_todo", {"title": "   "})

        with pytest.raises(ToolValidationError):
            registry.execute("update_todo", {"todo_id": 1})

        with pytest.raises(ToolExecutionError, match="not found"):
            registry.execute("update_todo", {"todo_id": 42, "status": "done"})
