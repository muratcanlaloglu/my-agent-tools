# my-agent-tools

My personal collection of tools for AI agents.

Framework-agnostic Python functions with Pydantic schemas, ready to plug into OpenAI, Anthropic, or custom agent loops.

## Tools

- `web_search` — Web search via [`ddgs`](https://github.com/deedy5/ddgs)
- `search_news` — Recent news search via [`ddgs`](https://github.com/deedy5/ddgs)
- `search_videos` — Video search via [`ddgs`](https://github.com/deedy5/ddgs)
- `read_page` — Fetch a URL and extract clean Markdown/text (`httpx` + `trafilatura` / `bs4`, with `ddgs.extract` fallback)
- `get_weather` — Current weather and forecast by city via [`wttr.in`](https://github.com/chubin/wttr.in)
- `get_current_time` — Current date/time for any IANA timezone (`zoneinfo`)
- `calculate` — Safe AST-based math expression evaluator

## Setup

```bash
uv sync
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
from my_agent_tools import default_registry

openai_tools = default_registry.to_openai_tools()
openai_responses_tools = default_registry.to_openai_responses_tools()
anthropic_tools = default_registry.to_anthropic_tools()

output_json = default_registry.execute_json(
    "web_search",
    '{"query": "latest python release", "max_results": 3}',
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
