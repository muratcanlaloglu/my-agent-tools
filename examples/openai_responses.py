"""Tool-calling loop using OpenAI Responses API.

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
    tools = default_registry.to_openai_responses_tools()

    input_items: list[Any] = [{"role": "user", "content": prompt}]

    while True:
        response = client.responses.create(
            model=model,
            instructions="You are a helpful assistant with access to tools.",
            input=input_items,
            tools=tools,
        )

        function_calls = [item for item in response.output if item.type == "function_call"]
        if not function_calls:
            return response.output_text

        input_items.extend(response.output)

        for call in function_calls:
            try:
                result = default_registry.execute_json(call.name, call.arguments)
            except ToolError as exc:
                result = json.dumps({"error": str(exc)})

            input_items.append(
                {
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": result,
                }
            )


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or "What is the weather in Istanbul right now?"
    print(run_agent(query))
