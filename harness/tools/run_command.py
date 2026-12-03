"""Implementation of the permission-gated `run_command` tool."""

from typing import Any, Callable, Dict, Union

from harness.security.execution import execute_shell_command
from harness.security.paths import (
    DEFAULT_MAX_TOOL_OUTPUT_CHARS,
    WorkspacePaths,
    truncate_output,
)
from harness.security.permissions import PermissionManager
from harness.tools.registry import ToolDefinition

TimeoutSource = Union[float, Callable[[], float]]


def make_run_command_tool(
    paths: WorkspacePaths,
    permissions: PermissionManager,
    timeout_seconds: TimeoutSource = 30.0,
    max_chars: int = DEFAULT_MAX_TOOL_OUTPUT_CHARS,
) -> ToolDefinition:
    """Create the workspace-scoped, permission-gated `run_command` tool."""

    def _run_command_handler(args: Dict[str, Any]) -> str:
        command: str = args["command"]
        if not command.strip():
            return "Error: command must not be empty."

        if not permissions.approve("run_command", command):
            return f"Denied: the user denied permission to run command: {command}"

        timeout_val = (
            timeout_seconds() if callable(timeout_seconds) else float(timeout_seconds)
        )
        result = execute_shell_command(
            command=command,
            cwd=paths.root,
            timeout_seconds=timeout_val,
        )

        if result.timed_out:
            return f"Error: command timed out after {timeout_val:g} seconds."

        parts = [f"exit code: {result.exit_code}"]
        if result.stdout:
            parts.append(result.stdout.rstrip("\r\n"))
        if result.stderr:
            parts.append(result.stderr.rstrip("\r\n"))
        combined = "\n".join(parts)
        return truncate_output(combined, max_chars=max_chars)

    return ToolDefinition(
        name="run_command",
        description=(
            "Run a shell command inside the project working directory and return "
            "its exit code, stdout, and stderr."
        ),
        parameters={
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Shell command to execute in the project working directory.",
                }
            },
            "required": ["command"],
        },
        handler=_run_command_handler,
        requires_permission=True,
    )
