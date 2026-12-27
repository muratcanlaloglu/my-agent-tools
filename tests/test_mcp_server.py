"""End-to-end unit tests for the MCP server."""

from __future__ import annotations

import json
from pathlib import Path

import anyio
import pytest
from mcp.client.session import ClientSession
from mcp.shared.memory import create_client_server_memory_streams

from my_agent_tools.mcp_server import build_mcp_registry, create_mcp_server, main


def test_build_mcp_registry_options(tmp_path: Path) -> None:
    default_reg = build_mcp_registry()
    assert len(default_reg) == 12
    assert "read_file" not in default_reg

    full_reg = build_mcp_registry(
        workspace=tmp_path,
        memory_db=":memory:",
        todo_db=":memory:",
    )
    assert len(full_reg) == 25
    assert {"read_file", "write_file", "save_memory", "add_todo"}.issubset(set(full_reg.names()))

    ro_reg = build_mcp_registry(workspace=tmp_path, read_only=True)
    assert "read_file" in ro_reg
    assert "write_file" not in ro_reg

    tagged_reg = build_mcp_registry(tags=["utility"])
    assert set(tagged_reg.names()) == {"get_current_time", "calculate"}


def test_mcp_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    main(["--tags", "utility", "--list-tools"])
    out = capsys.readouterr().out
    assert "get_current_time:" in out
    assert "calculate:" in out
    assert "web_search:" not in out


def test_mcp_server_protocol_list_and_call_tools(tmp_path: Path) -> None:
    async def _exercise() -> None:
        registry = build_mcp_registry(
            workspace=tmp_path,
            memory_db=":memory:",
            todo_db=":memory:",
        )
        server = create_mcp_server(registry, output_format="json")

        async with create_client_server_memory_streams() as (client_streams, server_streams):
            client_read, client_write = client_streams
            server_read, server_write = server_streams

            async with anyio.create_task_group() as tg:
                tg.start_soon(
                    server.run,
                    server_read,
                    server_write,
                    server.create_initialization_options(),
                )

                async with ClientSession(client_read, client_write) as session:
                    init_res = await session.initialize()
                    assert init_res.server_info.name == "my-agent-tools"

                    listed = await session.list_tools()
                    names = {t.name for t in listed.tools}
                    assert len(names) == 25
                    assert {"web_search", "calculate", "write_file", "save_memory", "add_todo"} <= (
                        names
                    )

                    # Call calculate
                    calc_res = await session.call_tool("calculate", {"expression": "sqrt(144) + 8"})
                    assert not calc_res.is_error
                    payload = json.loads(calc_res.content[0].text)
                    assert payload["result"] == 20
                    assert calc_res.structured_content["result"] == 20

                    # Call sandboxed filesystem write + read
                    write_res = await session.call_tool(
                        "write_file",
                        {"path": "hello.txt", "content": "mcp works"},
                    )
                    assert not write_res.is_error
                    read_res = await session.call_tool("read_file", {"path": "hello.txt"})
                    assert json.loads(read_res.content[0].text)["content"] == "mcp works"

                    # Call memory + todo
                    mem_res = await session.call_tool(
                        "save_memory",
                        {"key": "env", "content": "MCP verified", "tags": ["test"]},
                    )
                    assert not mem_res.is_error

                    todo_res = await session.call_tool(
                        "add_todo",
                        {"title": "Ship MCP server", "priority": "high"},
                    )
                    assert not todo_res.is_error

                    # Tool errors return is_error=True cleanly without crashing the session
                    err_res = await session.call_tool("calculate", {"expression": "1 / 0"})
                    assert err_res.is_error is True
                    assert "Division by zero" in err_res.content[0].text

                    missing_res = await session.call_tool("nonexistent_tool", {})
                    assert missing_res.is_error is True

                tg.cancel_scope.cancel()

    anyio.run(_exercise)


def test_mcp_server_markdown_output_format() -> None:
    async def _exercise() -> None:
        registry = build_mcp_registry(tags=["utility"])
        server = create_mcp_server(registry, output_format="markdown")

        async with create_client_server_memory_streams() as (client_streams, server_streams):
            client_read, client_write = client_streams
            server_read, server_write = server_streams

            async with anyio.create_task_group() as tg:
                tg.start_soon(
                    server.run,
                    server_read,
                    server_write,
                    server.create_initialization_options(),
                )

                async with ClientSession(client_read, client_write) as session:
                    await session.initialize()
                    res = await session.call_tool("calculate", {"expression": "6 * 7"})
                    assert not res.is_error
                    assert res.content[0].text == "6 * 7 = 42"
                    assert res.structured_content["result"] == 42

                tg.cancel_scope.cancel()

    anyio.run(_exercise)
