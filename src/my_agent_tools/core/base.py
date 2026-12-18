"""Core Tool abstraction and ToolRegistry for framework-agnostic agent tools."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ValidationError

from my_agent_tools.core.exceptions import (
    ToolError,
    ToolExecutionError,
    ToolNotFoundError,
    ToolValidationError,
)
from my_agent_tools.core.schemas import (
    to_anthropic_schema,
    to_json_schema,
    to_openai_responses_schema,
    to_openai_schema,
)

InputT = TypeVar("InputT", bound=BaseModel)
OutputT = TypeVar("OutputT", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class Tool(Generic[InputT, OutputT]):
    """A self-describing, framework-agnostic tool with Pydantic input/output schemas."""

    name: str
    description: str
    input_model: type[InputT]
    output_model: type[OutputT]
    handler: Callable[[InputT], OutputT]
    tags: tuple[str, ...] = field(default_factory=tuple)

    def validate_input(
        self,
        arguments: InputT | dict[str, Any] | str | None = None,
        /,
        **kwargs: Any,
    ) -> InputT:
        """Parse and validate tool arguments from a model, dict, JSON string, or kwargs."""
        if isinstance(arguments, self.input_model):
            if kwargs:
                raise ToolValidationError(
                    "Cannot pass both a validated input model and keyword arguments.",
                    tool_name=self.name,
                )
            return arguments

        payload: dict[str, Any]
        if arguments is None:
            payload = dict(kwargs)
        elif isinstance(arguments, str):
            try:
                parsed = json.loads(arguments)
            except json.JSONDecodeError as exc:
                raise ToolValidationError(
                    f"Invalid JSON arguments for tool '{self.name}': {exc}",
                    tool_name=self.name,
                ) from exc
            if not isinstance(parsed, dict):
                raise ToolValidationError(
                    f"Tool '{self.name}' expects a JSON object of arguments.",
                    tool_name=self.name,
                )
            payload = {**parsed, **kwargs}
        elif isinstance(arguments, dict):
            payload = {**arguments, **kwargs}
        else:
            raise ToolValidationError(
                f"Unsupported argument type for tool '{self.name}': {type(arguments).__name__}",
                tool_name=self.name,
            )

        try:
            return self.input_model.model_validate(payload)
        except ValidationError as exc:
            raise ToolValidationError(
                f"Invalid arguments for tool '{self.name}': {exc}",
                tool_name=self.name,
            ) from exc

    def run(
        self,
        arguments: InputT | dict[str, Any] | str | None = None,
        /,
        **kwargs: Any,
    ) -> OutputT:
        """Validate inputs and execute the tool, returning a structured Pydantic model."""
        validated = self.validate_input(arguments, **kwargs)
        try:
            result = self.handler(validated)
        except ToolError:
            raise
        except Exception as exc:
            raise ToolExecutionError(
                f"Tool '{self.name}' failed: {exc}",
                tool_name=self.name,
            ) from exc

        if not isinstance(result, self.output_model):
            return self.output_model.model_validate(result)
        return result

    def __call__(
        self,
        arguments: InputT | dict[str, Any] | str | None = None,
        /,
        **kwargs: Any,
    ) -> OutputT:
        """Shorthand for `tool.run(...)`."""
        return self.run(arguments, **kwargs)

    def run_json(
        self,
        arguments: InputT | dict[str, Any] | str | None = None,
        /,
        **kwargs: Any,
    ) -> str:
        """Execute the tool and return the result serialized as a JSON string."""
        output = self.run(arguments, **kwargs)
        return output.model_dump_json()

    def to_json_schema(self, *, strict: bool = False) -> dict[str, Any]:
        """Return the raw JSON Schema for this tool's input parameters."""
        return to_json_schema(self.input_model, strict=strict)

    def to_openai_schema(self, *, strict: bool = False) -> dict[str, Any]:
        """Return an OpenAI Chat Completions function tool schema."""
        return to_openai_schema(
            name=self.name,
            description=self.description,
            input_model=self.input_model,
            strict=strict,
        )

    def to_openai_responses_schema(self, *, strict: bool = False) -> dict[str, Any]:
        """Return an OpenAI Responses API function tool schema."""
        return to_openai_responses_schema(
            name=self.name,
            description=self.description,
            input_model=self.input_model,
            strict=strict,
        )

    def to_anthropic_schema(self) -> dict[str, Any]:
        """Return an Anthropic-compatible tool schema."""
        return to_anthropic_schema(
            name=self.name,
            description=self.description,
            input_model=self.input_model,
        )


class ToolRegistry:
    """Registry for organizing, exporting schemas, and dispatching agent tools."""

    def __init__(self, tools: list[Tool[Any, Any]] | None = None) -> None:
        self._tools: dict[str, Tool[Any, Any]] = {}
        if tools:
            for tool in tools:
                self.register(tool)

    def register(self, tool: Tool[Any, Any], *, overwrite: bool = False) -> Tool[Any, Any]:
        """Register a tool by its unique name."""
        if not overwrite and tool.name in self._tools:
            raise ValueError(f"Tool '{tool.name}' is already registered.")
        self._tools[tool.name] = tool
        return tool

    def get(self, name: str) -> Tool[Any, Any]:
        """Retrieve a registered tool by name."""
        try:
            return self._tools[name]
        except KeyError as exc:
            raise ToolNotFoundError(
                f"Tool '{name}' is not registered.",
                tool_name=name,
            ) from exc

    def list(self, *, tag: str | None = None) -> list[Tool[Any, Any]]:
        """List registered tools, optionally filtered by tag."""
        if tag is None:
            return list(self._tools.values())
        return [tool for tool in self._tools.values() if tag in tool.tags]

    def names(self, *, tag: str | None = None) -> list[str]:
        """Return registered tool names, optionally filtered by tag."""
        return [tool.name for tool in self.list(tag=tag)]

    def execute(
        self,
        name: str,
        arguments: BaseModel | dict[str, Any] | str | None = None,
        /,
        **kwargs: Any,
    ) -> BaseModel:
        """Look up and execute a tool by name."""
        return self.get(name).run(arguments, **kwargs)

    def execute_json(
        self,
        name: str,
        arguments: BaseModel | dict[str, Any] | str | None = None,
        /,
        **kwargs: Any,
    ) -> str:
        """Look up and execute a tool by name, returning a JSON string."""
        return self.get(name).run_json(arguments, **kwargs)

    def to_json_schemas(
        self,
        *,
        tag: str | None = None,
        strict: bool = False,
    ) -> list[dict[str, Any]]:
        """Export tool metadata and input JSON Schemas for all matching tools."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.to_json_schema(strict=strict),
            }
            for tool in self.list(tag=tag)
        ]

    def to_openai_tools(
        self,
        *,
        tag: str | None = None,
        strict: bool = False,
    ) -> list[dict[str, Any]]:
        """Export all matching tools in OpenAI Chat Completions format."""
        return [tool.to_openai_schema(strict=strict) for tool in self.list(tag=tag)]

    def to_openai_responses_tools(
        self,
        *,
        tag: str | None = None,
        strict: bool = False,
    ) -> list[dict[str, Any]]:
        """Export all matching tools in OpenAI Responses API format."""
        return [tool.to_openai_responses_schema(strict=strict) for tool in self.list(tag=tag)]

    def to_anthropic_tools(self, *, tag: str | None = None) -> list[dict[str, Any]]:
        """Export all matching tools in Anthropic tool schema format."""
        return [tool.to_anthropic_schema() for tool in self.list(tag=tag)]

    def __contains__(self, name: str) -> bool:
        return name in self._tools

    def __len__(self) -> int:
        return len(self._tools)

    def __iter__(self) -> Iterator[Tool[Any, Any]]:
        return iter(self._tools.values())
