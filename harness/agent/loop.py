"""Iterative tool-calling agent loop."""

from typing import Any, Callable, Dict, List, Optional

from harness.llm.client import LLMClient
from harness.tools.registry import ToolRegistry
from harness.utils.logging import HarnessLogger


def agent_loop(
    messages: List[Dict[str, Any]],
    client: LLMClient,
    registry: ToolRegistry,
    logger: Optional[HarnessLogger] = None,
    max_steps: int = 20,
    post_step_hook: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
) -> str:
    """Run the model <-> tool execution loop until a final text answer or step cap.

    On each iteration:
    1. Send `messages` and `registry.schemas()` to the LLM.
    2. Append the sanitized assistant message to `messages`.
    3. If the assistant made no tool calls, return its text answer.
    4. Otherwise execute every requested tool in order, append matching `role: "tool"`
       result messages, run any `post_step_hook` (e.g. context compaction), and repeat.
    """
    tool_schemas = registry.schemas()
    safe_max_steps = max(1, max_steps)

    for _step in range(safe_max_steps):
        response = client.chat(
            messages=messages,
            tools=tool_schemas if tool_schemas else None,
        )
        messages.append(response.to_assistant_message())

        if not response.has_tool_calls:
            return response.content or ""

        for call in response.tool_calls:
            if logger is not None:
                logger.tool_call(call.name, call.arguments)
            result_text = registry.execute(call.name, call.arguments)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": result_text,
                }
            )

        if post_step_hook is not None:
            post_step_hook(messages)

    stop_msg = f"Stopped: reached the step limit ({safe_max_steps} steps)."
    if logger is not None:
        logger.warn(stop_msg)
    return stop_msg
