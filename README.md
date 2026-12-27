# my-agent-tools

My personal collection of tools for AI agents.

Framework-agnostic Python functions with Pydantic schemas, ready to plug into OpenAI, Anthropic, or custom agent loops.

## Tools

### Built-in (`default_registry`)
- `web_search` — Web search via [`ddgs`](https://github.com/deedy5/ddgs)
- `search_news` — Recent news search via [`ddgs`](https://github.com/deedy5/ddgs)
- `search_videos` — Video search via [`ddgs`](https://github.com/deedy5/ddgs)
- `read_page` — Fetch a URL and extract clean Markdown/text (`httpx` + `trafilatura` / `bs4`, with `ddgs.extract` fallback and automatic PDF extraction)
- `fetch_rss` — Parse RSS 2.0 and Atom XML feeds
- `http_request` — Send HTTP requests (`GET`/`POST`/`PUT`/`PATCH`/`DELETE`/`HEAD`) with optional domain/method allowlists
- `read_pdf` — Extract text and metadata from PDF URLs or sandboxed local PDFs (`pypdf`) with page range pagination
- `get_youtube_transcript` — Fetch YouTube video captions/transcripts by URL or ID (`youtube-transcript-api`)
- `get_weather` — Current weather and forecast by city via [`wttr.in`](https://github.com/chubin/wttr.in)
- `convert_currency` — Live ECB currency conversion via [`frankfurter.dev`](https://frankfurter.dev)
- `get_current_time` — Current date/time for any IANA timezone (`zoneinfo`)
- `calculate` — Safe AST-based math expression evaluator

### Sandboxed & Stateful Toolsets
- **Filesystem (`create_filesystem_tools(root_dir=...)`)**: `read_file`, `write_file`, `edit_file`, `list_dir`, `search_files` — Scoped strictly to `root_dir` (blocks path traversal and symlink escapes)
- **Memory (`create_memory_tools(db_path=...)`)**: `save_memory`, `search_memory`, `list_memories`, `delete_memory` — SQLite + FTS5 full-text search (supports `":memory:"` or persistent `.db` file)
- **Todo (`create_todo_tools(db_path=...)`)**: `add_todo`, `update_todo`, `list_todos`, `delete_todo` — SQLite-backed task & plan tracking

## Setup

```bash
uv sync
# With MCP server support:
uv sync --extra mcp
```

## MCP Server

Run all tools as a stdio MCP server (compatible with Claude Desktop, Cursor, Antigravity, etc.):

```bash
# Built-in stateless tools (12 tools)
uv run my-agent-tools-mcp

# Enable sandboxed filesystem, persistent memory, and todo tools (all 25 tools)
uv run my-agent-tools-mcp \
  --workspace ./workspace \
  --memory-db ./agent_memory.db \
  --todo-db ./agent_todos.db
```

Example MCP client config (`claude_desktop_config.json` / Cursor `mcp.json`):

```json
{
  "mcpServers": {
    "my-agent-tools": {
      "command": "uv",
      "args": [
        "--directory", "/path/to/my-agent-tools",
        "run", "my-agent-tools-mcp",
        "--workspace", "/path/to/workspace",
        "--memory-db", "/path/to/memory.db",
        "--todo-db", "/path/to/todos.db"
      ]
    }
  }
}
```

## Usage

### Direct Python

```python
from my_agent_tools import calculate, get_current_time, get_weather, read_page, web_search

print(get_current_time("Europe/Istanbul").to_markdown())
print(calculate("sqrt(144) + 2**8").to_markdown())
print(get_weather("Istanbul").to_markdown())

results = web_search("python pydantic", max_results=5)
print(results.to_markdown())

if results.results:
    page = read_page(results.results[0].url, max_chars=8000)
    print(page.to_markdown())
```

### With an Agent / LLM Tool Calling

```python
from my_agent_tools import (
    create_default_registry,
    create_filesystem_tools,
    create_memory_tools,
    create_todo_tools,
)

registry = create_default_registry()

# Optionally attach sandboxed filesystem, persistent memory, and todo tools
for tool in create_filesystem_tools("./workspace"):
    registry.register(tool)
for tool in create_memory_tools("./agent_memory.db"):
    registry.register(tool)
for tool in create_todo_tools("./agent_todos.db"):
    registry.register(tool)

openai_tools = registry.to_openai_tools()
openai_responses_tools = registry.to_openai_responses_tools()
anthropic_tools = registry.to_anthropic_tools()

output_json = registry.execute_json(
    "convert_currency",
    '{"amount": 100, "from_currency": "USD", "to_currency": "TRY"}',
)
```

See [`examples/`](examples/) for full working scripts (`openai_chat_completions.py`, `openai_responses.py`, `langchain_agent.py`, and `direct_usage.py`).

### Adding a New Tool

```python
from pydantic import BaseModel, Field
from my_agent_tools import Tool, default_registry


class EchoInput(BaseModel):
    text: str = Field(..., description="Text to echo.")


class EchoOutput(BaseModel):
    text: str


echo_tool = Tool(
    name="echo",
    description="Echo text back.",
    input_model=EchoInput,
    output_model=EchoOutput,
    handler=lambda params: EchoOutput(text=params.text),
)

default_registry.register(echo_tool)
```

## Dev

```bash
uv run pytest
uv run ruff check .
```
