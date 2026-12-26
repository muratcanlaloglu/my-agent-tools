"""Pydantic input and output models for todo / task tracking tools."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

TodoStatus = Literal["pending", "in_progress", "done", "cancelled"]
TodoPriority = Literal["low", "medium", "high"]

_STATUS_MARKERS: dict[str, str] = {
    "pending": "[ ]",
    "in_progress": "[~]",
    "done": "[x]",
    "cancelled": "[-]",
}


class TodoItem(BaseModel):
    """A single todo/plan task item."""

    id: int = Field(description="Unique numeric todo ID.")
    title: str = Field(description="Short task title.")
    status: TodoStatus = Field(default="pending", description="Current task status.")
    priority: TodoPriority = Field(default="medium", description="Task priority level.")
    notes: str = Field(default="", description="Optional details or progress notes.")
    created_at: str = Field(description="UTC ISO 8601 creation timestamp.")
    updated_at: str = Field(description="UTC ISO 8601 last update timestamp.")

    def to_markdown_line(self) -> str:
        """Render the todo item as a Markdown checklist line."""
        marker = _STATUS_MARKERS.get(self.status, "[ ]")
        priority_tag = f" ({self.priority})" if self.priority != "medium" else ""
        line = f"- {marker} #{self.id} {self.title}{priority_tag}"
        if self.notes:
            line += f" — {self.notes}"
        return line


class AddTodoInput(BaseModel):
    """Input parameters for `add_todo`."""

    title: str = Field(..., min_length=1, description="Short imperative title of the task.")
    priority: TodoPriority = Field(
        default="medium",
        description="Task priority: 'low', 'medium', or 'high'.",
    )
    notes: str = Field(default="", description="Optional details or context for the task.")

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("title must not be empty.")
        return stripped

    @field_validator("notes")
    @classmethod
    def _strip_notes(cls, value: str) -> str:
        return value.strip()


class AddTodoOutput(BaseModel):
    """Structured output returned by `add_todo`."""

    todo: TodoItem = Field(description="Newly created todo item.")

    def to_markdown(self) -> str:
        """Render creation confirmation."""
        return f"Added todo:\n{self.todo.to_markdown_line()}"


class UpdateTodoInput(BaseModel):
    """Input parameters for `update_todo`."""

    todo_id: int = Field(..., ge=1, description="Numeric ID of the todo to update.")
    status: TodoStatus | None = Field(
        default=None,
        description="New status: 'pending', 'in_progress', 'done', or 'cancelled'.",
    )
    title: str | None = Field(default=None, description="Updated task title.")
    priority: TodoPriority | None = Field(
        default=None,
        description="Updated priority: 'low', 'medium', or 'high'.",
    )
    notes: str | None = Field(default=None, description="Updated task notes.")

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("title must not be empty.")
        return stripped

    @field_validator("notes")
    @classmethod
    def _strip_notes(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def _require_update_field(self) -> UpdateTodoInput:
        if (
            self.status is None
            and self.title is None
            and self.priority is None
            and self.notes is None
        ):
            raise ValueError(
                "Provide at least one field to update (status, title, priority, or notes)."
            )
        return self


class UpdateTodoOutput(BaseModel):
    """Structured output returned by `update_todo`."""

    todo: TodoItem = Field(description="Updated todo item.")

    def to_markdown(self) -> str:
        """Render update confirmation."""
        return f"Updated todo:\n{self.todo.to_markdown_line()}"


class ListTodosInput(BaseModel):
    """Input parameters for `list_todos`."""

    status: TodoStatus | None = Field(
        default=None,
        description="Optional status filter ('pending', 'in_progress', 'done', 'cancelled').",
    )
    include_completed: bool = Field(
        default=True,
        description="Include 'done' and 'cancelled' items when no explicit status filter is set.",
    )


class ListTodosOutput(BaseModel):
    """Structured output returned by `list_todos`."""

    todos: list[TodoItem] = Field(default_factory=list, description="Matching todo items.")
    total_todos: int = Field(description="Number of returned todo items.")

    def to_markdown(self) -> str:
        """Render todos as a Markdown checklist."""
        if not self.todos:
            return "No todos found."
        lines = ["Todos:"]
        lines.extend(item.to_markdown_line() for item in self.todos)
        return "\n".join(lines)


class DeleteTodoInput(BaseModel):
    """Input parameters for `delete_todo`."""

    todo_id: int = Field(..., ge=1, description="Numeric ID of the todo to delete.")


class DeleteTodoOutput(BaseModel):
    """Structured output returned by `delete_todo`."""

    deleted: bool = Field(description="True if the todo was found and deleted.")
    todo_id: int = Field(description="Requested todo ID.")

    def to_markdown(self) -> str:
        """Render deletion result."""
        if not self.deleted:
            return f"Todo #{self.todo_id} was not found."
        return f"Deleted todo #{self.todo_id}."
