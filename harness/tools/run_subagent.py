"""Implementation of the `run_subagent` tool for isolated context delegation."""

from typing import Any, Callable, Dict, Optional

from harness.agent.loop import agent_loop
from harness.llm.client import LLMClient
from harness.security.paths import DEFAULT_MAX_TOOL_OUTPUT_CHARS, truncate_output
from harness.tools.registry import ToolDefinition, ToolRegistry
from harness.utils.logging import HarnessLogger


def make_run_subagent_tool(
    client: LLMClient,
    parent_registry: ToolRegistry,
    system_prompt_builder: Callable[[ToolRegistry], str],
    logger: Optional[HarnessLogger] = None,
    max_steps: int = 15,
    max_output_chars: int = DEFAULT_MAX_TOOL_OUTPUT_CHARS,
) -> ToolDefinition:
    """Create the `run_subagent` tool with fresh history and recursion prevention.

    Key architectural guarantees:
    1. Context isolation: starts a brand-new `messages` list (`[system, user(task)]`)
       so intermediate file reads and command outputs never accumulate in the parent.
    2. Non-recursion: strips `run_subagent` via `parent_registry.without("run_subagent")`
       so a subagent can neither see `run_subagent` in its tool schemas nor invoke it.
    3. Shared security boundary: inherits the parent's `WorkspacePaths` and
       `PermissionManager` instances on all remaining tools.
    """

    def _run_subagent_handler(args: Dict[str, Any]) -> str:
        task: str = args["task"].strip()
        if not task:
            return "Error: subagent task description must not be empty."

        child_registry = parent_registry.without("run_subagent")
        sub_system_prompt = system_prompt_builder(child_registry)
        sub_messages = [
            {"role": "system", "content": sub_system_prompt},
            {"role": "user", "content": task},
        ]

        if logger is not None:
            logger.info("    [subagent] starting isolated subagent loop")

        final_answer = agent_loop(
            messages=sub_messages,
            client=client,
            registry=child_registry,
            logger=logger,
            max_steps=max_steps,
        )
        return truncate_output(final_answer, max_chars=max_output_chars)

    return ToolDefinition(
        name="run_subagent",
        description=(
            "Delegate a self-contained research or multi-file inspection task to an "
            "isolated subagent with its own fresh conversation history, returning "
            "only its concise final answer."
        ),
        parameters={
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": (
                        "Complete, self-contained description of what the subagent "
                        "should investigate or accomplish."
                    ),
                }
            },
            "required": ["task"],
        },
        handler=_run_subagent_handler,
        requires_permission=False,
    )
