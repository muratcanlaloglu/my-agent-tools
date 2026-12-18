"""Schema export helpers for LLM tool-calling interfaces."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from pydantic import BaseModel


def to_json_schema(model: type[BaseModel], *, strict: bool = False) -> dict[str, Any]:
    """Generate a clean JSON Schema dictionary from a Pydantic model."""
    schema = deepcopy(model.model_json_schema())
    schema.pop("title", None)

    if strict:
        _enforce_strict_schema(schema)

    return schema


def to_openai_schema(
    *,
    name: str,
    description: str,
    input_model: type[BaseModel],
    strict: bool = False,
) -> dict[str, Any]:
    """Export tool definition in OpenAI Chat Completions function format."""
    function_def: dict[str, Any] = {
        "name": name,
        "description": description,
        "parameters": to_json_schema(input_model, strict=strict),
    }
    if strict:
        function_def["strict"] = True

    return {
        "type": "function",
        "function": function_def,
    }


def to_openai_responses_schema(
    *,
    name: str,
    description: str,
    input_model: type[BaseModel],
    strict: bool = False,
) -> dict[str, Any]:
    """Export tool definition in OpenAI Responses API function format."""
    schema: dict[str, Any] = {
        "type": "function",
        "name": name,
        "description": description,
        "parameters": to_json_schema(input_model, strict=strict),
    }
    if strict:
        schema["strict"] = True

    return schema


def to_anthropic_schema(
    *,
    name: str,
    description: str,
    input_model: type[BaseModel],
) -> dict[str, Any]:
    """Export tool definition in Anthropic Messages API tool format."""
    return {
        "name": name,
        "description": description,
        "input_schema": to_json_schema(input_model, strict=False),
    }


def _enforce_strict_schema(node: dict[str, Any]) -> None:
    """Recursively enforce OpenAI strict JSON Schema constraints."""
    if node.get("type") == "object" or "properties" in node:
        node["additionalProperties"] = False
        properties = node.get("properties", {})
        if isinstance(properties, dict):
            node["required"] = list(properties.keys())
            for prop in properties.values():
                if isinstance(prop, dict):
                    _enforce_strict_schema(prop)

    if "$defs" in node and isinstance(node["$defs"], dict):
        for definition in node["$defs"].values():
            if isinstance(definition, dict):
                _enforce_strict_schema(definition)

    for key in ("anyOf", "oneOf", "allOf"):
        if key in node and isinstance(node[key], list):
            for item in node[key]:
                if isinstance(item, dict):
                    _enforce_strict_schema(item)

    items = node.get("items")
    if isinstance(items, dict):
        _enforce_strict_schema(items)
