"""SQLite-backed todo / task list store and agent tools."""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any

from my_agent_tools.core.base import Tool
from my_agent_tools.core.exceptions import ToolExecutionError
from my_agent_tools.tools.todo.models import (
    AddTodoInput,
    AddTodoOutput,
    DeleteTodoInput,
    DeleteTodoOutput,
    ListTodosInput,
    ListTodosOutput,
    TodoItem,
    TodoPriority,
    TodoStatus,
    UpdateTodoInput,
    UpdateTodoOutput,
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class TodoStore:
    """Thread-safe SQLite store for agent task planning and tracking."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            if self._db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS todos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    priority TEXT NOT NULL DEFAULT 'medium',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def add(
        self,
        title: str,
        *,
        priority: TodoPriority = "medium",
        notes: str = "",
    ) -> AddTodoOutput:
        params = AddTodoInput(title=title, priority=priority, notes=notes)
        return self._add(params)

    def _add(self, params: AddTodoInput) -> AddTodoOutput:
        now = _utc_now_iso()
        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO todos(title, status, priority, notes, created_at, updated_at)
                VALUES (?, 'pending', ?, ?, ?, ?)
                """,
                (params.title, params.priority, params.notes, now, now),
            )
            row = self._conn.execute(
                "SELECT * FROM todos WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        return AddTodoOutput(todo=_row_to_todo(row))

    def update(
        self,
        todo_id: int,
        *,
        status: TodoStatus | None = None,
        title: str | None = None,
        priority: TodoPriority | None = None,
        notes: str | None = None,
    ) -> UpdateTodoOutput:
        params = UpdateTodoInput(
            todo_id=todo_id,
            status=status,
            title=title,
            priority=priority,
            notes=notes,
        )
        return self._update(params)

    def _update(self, params: UpdateTodoInput) -> UpdateTodoOutput:
        now = _utc_now_iso()
        with self._lock, self._conn:
            existing = self._conn.execute(
                "SELECT * FROM todos WHERE id = ?",
                (params.todo_id,),
            ).fetchone()
            if existing is None:
                raise ToolExecutionError(
                    f"Todo #{params.todo_id} not found.",
                    tool_name="update_todo",
                )

            new_title = params.title if params.title is not None else existing["title"]
            new_status = params.status if params.status is not None else existing["status"]
            new_priority = params.priority if params.priority is not None else existing["priority"]
            new_notes = params.notes if params.notes is not None else existing["notes"]

            self._conn.execute(
                """
                UPDATE todos
                SET title = ?, status = ?, priority = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_title, new_status, new_priority, new_notes, now, params.todo_id),
            )
            row = self._conn.execute(
                "SELECT * FROM todos WHERE id = ?",
                (params.todo_id,),
            ).fetchone()
        return UpdateTodoOutput(todo=_row_to_todo(row))

    def list(
        self,
        *,
        status: TodoStatus | None = None,
        include_completed: bool = True,
    ) -> ListTodosOutput:
        params = ListTodosInput(status=status, include_completed=include_completed)
        return self._list(params)

    def _list(self, params: ListTodosInput) -> ListTodosOutput:
        with self._lock:
            if params.status is not None:
                rows = self._conn.execute(
                    "SELECT * FROM todos WHERE status = ? ORDER BY id ASC",
                    (params.status,),
                ).fetchall()
            elif not params.include_completed:
                rows = self._conn.execute(
                    "SELECT * FROM todos WHERE status IN ('pending', 'in_progress') ORDER BY id ASC"
                ).fetchall()
            else:
                rows = self._conn.execute("SELECT * FROM todos ORDER BY id ASC").fetchall()

        todos = [_row_to_todo(r) for r in rows]
        return ListTodosOutput(todos=todos, total_todos=len(todos))

    def delete(self, todo_id: int) -> DeleteTodoOutput:
        params = DeleteTodoInput(todo_id=todo_id)
        return self._delete(params)

    def _delete(self, params: DeleteTodoInput) -> DeleteTodoOutput:
        with self._lock, self._conn:
            cursor = self._conn.execute("DELETE FROM todos WHERE id = ?", (params.todo_id,))
            deleted = cursor.rowcount > 0
        return DeleteTodoOutput(deleted=deleted, todo_id=params.todo_id)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> TodoStore:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()


def _row_to_todo(row: sqlite3.Row) -> TodoItem:
    return TodoItem(
        id=int(row["id"]),
        title=str(row["title"]),
        status=row["status"],
        priority=row["priority"],
        notes=str(row["notes"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def create_add_todo_tool(store: TodoStore) -> Tool[AddTodoInput, AddTodoOutput]:
    """Create an `add_todo` tool bound to `store`."""
    return Tool(
        name="add_todo",
        description="Add a new task to the todo list with optional priority and notes.",
        input_model=AddTodoInput,
        output_model=AddTodoOutput,
        handler=store._add,
        tags=("todo", "write"),
    )


def create_update_todo_tool(store: TodoStore) -> Tool[UpdateTodoInput, UpdateTodoOutput]:
    """Create an `update_todo` tool bound to `store`."""
    return Tool(
        name="update_todo",
        description="Update a todo's status, title, priority, or notes by its numeric ID.",
        input_model=UpdateTodoInput,
        output_model=UpdateTodoOutput,
        handler=store._update,
        tags=("todo", "write"),
    )


def create_list_todos_tool(store: TodoStore) -> Tool[ListTodosInput, ListTodosOutput]:
    """Create a `list_todos` tool bound to `store`."""
    return Tool(
        name="list_todos",
        description="List tasks in the todo list, optionally filtered by status.",
        input_model=ListTodosInput,
        output_model=ListTodosOutput,
        handler=store._list,
        tags=("todo", "read"),
    )


def create_delete_todo_tool(store: TodoStore) -> Tool[DeleteTodoInput, DeleteTodoOutput]:
    """Create a `delete_todo` tool bound to `store`."""
    return Tool(
        name="delete_todo",
        description="Delete a task from the todo list by its numeric ID.",
        input_model=DeleteTodoInput,
        output_model=DeleteTodoOutput,
        handler=store._delete,
        tags=("todo", "write"),
    )


def create_todo_tools(
    db_path: str | Path = ":memory:",
    *,
    store: TodoStore | None = None,
) -> list[Tool[Any, Any]]:
    """Create all 4 todo tools sharing a single SQLite `TodoStore`."""
    backing_store = store if store is not None else TodoStore(db_path)
    return [
        create_add_todo_tool(backing_store),
        create_update_todo_tool(backing_store),
        create_list_todos_tool(backing_store),
        create_delete_todo_tool(backing_store),
    ]
