"""Model Context Protocol (MCP) stdio server exposing `my_agent_tools`."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

import anyio

from my_agent_tools import (
    ToolError,
    ToolRegistry,
    __version__,
    create_default_registry,
    create_filesystem_tools,
    create_memory_tools,
    create_read_pdf_tool,
    create_todo_tools,
)

OutputFormat = Literal["json", "markdown"]


def _import_mcp() -> tuple[Any, Any, Any]:
    try:
        from mcp import types
        from mcp.server import Server
        from mcp.server.stdio import stdio_server
    except ImportError as exc:
        raise ImportError(
            "MCP support requires the optional 'mcp' dependency. "
            "Install it with: pip install 'my-agent-tools[mcp]' (or uv sync --extra mcp)."
        ) from exc
    return Server, stdio_server, types


def build_mcp_registry(
    *,
    workspace: str | Path | None = None,
    read_only: bool = False,
    memory_db: str | Path | None = None,
    todo_db: str | Path | None = None,
    tags: Sequence[str] | None = None,
) -> ToolRegistry:
    """Build a `ToolRegistry` configured for the MCP server."""
    registry = create_default_registry()

    if workspace is not None:
        workspace_path = Path(workspace).resolve()
        for tool in create_filesystem_tools(workspace_path, allow_write=not read_only):
            registry.register(tool)
        registry.register(create_read_pdf_tool(root_dir=workspace_path), overwrite=True)

    if memory_db is not None:
        for tool in create_memory_tools(memory_db):
            registry.register(tool)

    if todo_db is not None:
        for tool in create_todo_tools(todo_db):
            registry.register(tool)

    if tags:
        wanted = {t.strip().lower() for t in tags if t.strip()}
        if wanted:
            filtered = [
                tool for tool in registry if any(tag.lower() in wanted for tag in tool.tags)
            ]
            return ToolRegistry(filtered)

    return registry


def create_mcp_server(
    registry: ToolRegistry | None = None,
    *,
    name: str = "my-agent-tools",
    output_format: OutputFormat = "json",
) -> Any:
    """Create a configured MCP `Server` exposing all tools from `registry`."""
    Server, _, types = _import_mcp()
    active_registry = registry if registry is not None else create_default_registry()

    async def _on_list_tools(ctx: Any, params: Any) -> Any:
        del ctx, params
        mcp_tools = [
            types.Tool(
                name=tool.name,
                description=tool.description,
                input_schema=tool.to_json_schema(),
            )
            for tool in active_registry
        ]
        return types.ListToolsResult(tools=mcp_tools)

    async def _on_call_tool(ctx: Any, params: Any) -> Any:
        del ctx
        arguments = params.arguments if isinstance(params.arguments, dict) else {}
        try:
            output = await anyio.to_thread.run_sync(
                active_registry.execute,
                params.name,
                arguments,
            )
        except ToolError as exc:
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=str(exc))],
                is_error=True,
            )

        if output_format == "markdown" and hasattr(output, "to_markdown"):
            text = str(output.to_markdown())
        else:
            text = output.model_dump_json()

        structured = output.model_dump(mode="json")
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=text)],
            structured_content=structured,
        )

    return Server(
        name,
        version=__version__,
        on_list_tools=_on_list_tools,
        on_call_tool=_on_call_tool,
    )


async def serve_stdio(server: Any) -> None:
    """Run an MCP server over standard input/output streams."""
    _, stdio_server, _ = _import_mcp()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="my-agent-tools-mcp",
        description="Run my-agent-tools as an MCP (Model Context Protocol) stdio server.",
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        default=None,
        help="Enable sandboxed filesystem tools and local PDF reading scoped to this directory.",
    )
    parser.add_argument(
        "--read-only",
        action="store_true",
        help="When --workspace is set, expose only read-only filesystem tools.",
    )
    parser.add_argument(
        "--memory-db",
        type=str,
        default=None,
        help="Enable SQLite FTS5 memory tools using this DB path (or ':memory:').",
    )
    parser.add_argument(
        "--todo-db",
        type=str,
        default=None,
        help="Enable SQLite todo tools using this DB path (or ':memory:').",
    )
    parser.add_argument(
        "--tags",
        type=str,
        default=None,
        help="Comma-separated tag filter (e.g. 'web,utility,filesystem').",
    )
    parser.add_argument(
        "--output-format",
        choices=("json", "markdown"),
        default="json",
        help="Text content format returned for tool calls (default: json).",
    )
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="Print enabled tools and exit without starting the MCP server.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    """CLI entrypoint for `my-agent-tools-mcp`."""
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    tags = [t.strip() for t in args.tags.split(",")] if args.tags else None

    registry = build_mcp_registry(
        workspace=args.workspace,
        read_only=args.read_only,
        memory_db=args.memory_db,
        todo_db=args.todo_db,
        tags=tags,
    )

    if args.list_tools:
        for tool in registry:
            print(f"{tool.name}: {tool.description}")
        return

    server = create_mcp_server(registry, output_format=args.output_format)
    asyncio.run(serve_stdio(server))


if __name__ == "__main__":
    main()
