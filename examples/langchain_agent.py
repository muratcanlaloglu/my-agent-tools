"""LangChain agent example using `default_registry` tools.

Requires:
    pip install langchain langchain-openai
    export OPENAI_API_KEY="sk-..."
"""

from __future__ import annotations

import json
import sys
from typing import Any

from langchain.agents import create_agent
from langchain_core.tools import StructuredTool

from my_agent_tools import Tool, ToolError, default_registry


def to_langchain_tool(tool: Tool[Any, Any]) -> StructuredTool:
    """Wrap a `my_agent_tools.Tool` as a LangChain `StructuredTool`."""

    def _run(**kwargs: Any) -> str:
        try:
            return tool.run_json(kwargs)
        except ToolError as exc:
            return json.dumps({"error": str(exc)})

    return StructuredTool.from_function(
        func=_run,
        name=tool.name,
        description=tool.description,
        args_schema=tool.input_model,
    )


def run_agent(prompt: str, *, model: str = "openai:gpt-4o-mini") -> str:
    lc_tools = [to_langchain_tool(t) for t in default_registry]

    agent = create_agent(
        model=model,
        tools=lc_tools,
        system_prompt="You are a helpful assistant with access to tools.",
    )

    result = agent.invoke(
        {"messages": [{"role": "user", "content": prompt}]}
    )
    return str(result["messages"][-1].content)


if __name__ == "__main__":
    query = (
        " ".join(sys.argv[1:])
        or "What time is it in Istanbul, what is the weather there, and what is sqrt(144) * 15?"
    )
    print(run_agent(query))
