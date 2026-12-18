"""Tool-calling loop using OpenAI Chat Completions API.

Requires:
    pip install openai
    export OPENAI_API_KEY="sk-..."
"""

from __future__ import annotations

import json
import sys
from typing import Any

from openai import OpenAI

from my_agent_tools import ToolError, default_registry


def run_agent(prompt: str, *, model: str = "gpt-4o-mini") -> str:
    client = OpenAI()
    tools = default_registry.to_openai_tools()

    messages: list[Any] = [
        {"role": "system", "content": "You are a helpful assistant with access to tools."},
        {"role": "user", "content": prompt},
    ]

    while True:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
        )
        message = response.choices[0].message
        messages.append(message)

        if not message.tool_calls:
            return message.content or ""

        for tool_call in message.tool_calls:
            name = tool_call.function.name
            arguments = tool_call.function.arguments

            try:
                result = default_registry.execute_json(name, arguments)
            except ToolError as exc:
                result = json.dumps({"error": str(exc)})

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                }
            )


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or "What is the weather in Istanbul right now?"
    print(run_agent(query))
