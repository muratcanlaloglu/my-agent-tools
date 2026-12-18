"""Custom exceptions for agent tools."""

from __future__ import annotations


class ToolError(Exception):
    """Base exception for all tool-related errors."""

    def __init__(self, message: str, *, tool_name: str | None = None) -> None:
        self.tool_name = tool_name
        super().__init__(message)


class ToolNotFoundError(ToolError):
    """Raised when a requested tool is not found in a registry."""


class ToolValidationError(ToolError):
    """Raised when tool input arguments fail validation."""


class ToolExecutionError(ToolError):
    """Raised when a tool fails during execution."""
