"""Unit tests for core Tool, ToolRegistry, and schema exporters."""

from __future__ import annotations

import json

import pytest
from pydantic import BaseModel, Field

from my_agent_tools import (
    Tool,
    ToolExecutionError,
    ToolNotFoundError,
    ToolRegistry,
    ToolValidationError,
    create_default_registry,
    default_registry,
)


class EchoInput(BaseModel):
    text: str = Field(..., min_length=1, description="Text to echo.")
    repeat: int = Field(default=1, ge=1, le=5, description="Repeat count.")


class EchoOutput(BaseModel):
    result: str


def _make_echo_tool() -> Tool[EchoInput, EchoOutput]:
    return Tool(
        name="echo",
        description="Echo text a given number of times.",
        input_model=EchoInput,
        output_model=EchoOutput,
        handler=lambda params: EchoOutput(result=" ".join([params.text] * params.repeat)),
        tags=("utility",),
    )


def test_tool_run_from_kwargs_dict_json_and_model() -> None:
    tool = _make_echo_tool()

    assert tool(text="hi", repeat=2) == EchoOutput(result="hi hi")
    assert tool.run({"text": "yo"}) == EchoOutput(result="yo")
    assert tool.run('{"text": "ok", "repeat": 3}') == EchoOutput(result="ok ok ok")
    assert tool.run(EchoInput(text="model", repeat=2)) == EchoOutput(result="model model")
    assert json.loads(tool.run_json({"text": "json"})) == {"result": "json"}


def test_tool_validation_errors() -> None:
    tool = _make_echo_tool()

    with pytest.raises(ToolValidationError):
        tool.run("{bad json")

    with pytest.raises(ToolValidationError):
        tool.run('["not", "an", "object"]')

    with pytest.raises(ToolValidationError):
        tool.run(text="", repeat=10)


def test_tool_execution_error_wrapping() -> None:
    def _boom(_: EchoInput) -> EchoOutput:
        raise RuntimeError("boom")

    tool = Tool(
        name="boom",
        description="Always fails.",
        input_model=EchoInput,
        output_model=EchoOutput,
        handler=_boom,
    )

    with pytest.raises(ToolExecutionError, match="boom"):
        tool.run(text="hello")


def test_schema_exporters() -> None:
    tool = _make_echo_tool()

    json_schema = tool.to_json_schema()
    assert "title" not in json_schema
    assert set(json_schema["properties"].keys()) == {"text", "repeat"}
    assert json_schema["required"] == ["text"]

    openai_schema = tool.to_openai_schema()
    assert openai_schema["type"] == "function"
    assert openai_schema["function"]["name"] == "echo"
    assert "strict" not in openai_schema["function"]

    strict_openai = tool.to_openai_schema(strict=True)
    assert strict_openai["function"]["strict"] is True
    assert strict_openai["function"]["parameters"]["additionalProperties"] is False
    assert set(strict_openai["function"]["parameters"]["required"]) == {"text", "repeat"}

    responses_schema = tool.to_openai_responses_schema()
    assert responses_schema["type"] == "function"
    assert responses_schema["name"] == "echo"
    assert "function" not in responses_schema
    assert "strict" not in responses_schema

    strict_responses = tool.to_openai_responses_schema(strict=True)
    assert strict_responses["strict"] is True
    assert strict_responses["parameters"]["additionalProperties"] is False
    assert set(strict_responses["parameters"]["required"]) == {"text", "repeat"}

    anthropic_schema = tool.to_anthropic_schema()
    assert anthropic_schema["name"] == "echo"
    assert "input_schema" in anthropic_schema


def test_registry_operations_and_default_registry() -> None:
    assert "web_search" in default_registry
    assert "search_news" in default_registry
    assert "search_videos" in default_registry
    assert "read_page" in default_registry
    assert "fetch_rss" in default_registry
    assert "http_request" in default_registry
    assert "read_pdf" in default_registry
    assert "get_youtube_transcript" in default_registry
    assert "get_weather" in default_registry
    assert "convert_currency" in default_registry
    assert "get_current_time" in default_registry
    assert "calculate" in default_registry
    assert len(default_registry) == 12
    assert default_registry.names(tag="web") == [
        "web_search",
        "search_news",
        "search_videos",
        "read_page",
        "fetch_rss",
        "http_request",
    ]
    assert default_registry.names(tag="search") == ["web_search"]
    assert default_registry.names(tag="news") == ["search_news"]
    assert default_registry.names(tag="videos") == ["search_videos"]
    assert default_registry.names(tag="rss") == ["fetch_rss"]
    assert default_registry.names(tag="http") == ["http_request"]
    assert default_registry.names(tag="documents") == ["read_pdf"]
    assert default_registry.names(tag="media") == ["get_youtube_transcript"]
    assert default_registry.names(tag="weather") == ["get_weather"]
    assert default_registry.names(tag="finance") == ["convert_currency"]
    assert default_registry.names(tag="utility") == ["get_current_time", "calculate"]
    assert len(default_registry.to_openai_tools()) == 12
    assert len(default_registry.to_openai_responses_tools()) == 12
    assert len(default_registry.to_anthropic_tools()) == 12
    assert len(default_registry.to_json_schemas()) == 12

    registry = create_default_registry()
    echo = _make_echo_tool()
    registry.register(echo)

    assert "echo" in registry
    assert registry.execute("echo", '{"text": "abc", "repeat": 2}') == EchoOutput(result="abc abc")
    assert json.loads(registry.execute_json("echo", {"text": "x"})) == {"result": "x"}

    with pytest.raises(ValueError):
        registry.register(echo)

    with pytest.raises(ToolNotFoundError):
        registry.get("missing")

    empty = ToolRegistry()
    assert len(empty) == 0
