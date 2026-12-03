"""Implementation of the `read_file` tool."""

import os
from typing import Any, Callable, Dict, Optional

from harness.security.paths import (
    DEFAULT_MAX_TOOL_OUTPUT_CHARS,
    WorkspacePaths,
    truncate_output,
)
from harness.tools.registry import ToolDefinition

MAX_RAW_READ_BYTES = 512 * 1024  # 512 KiB safety cap before UTF-8 decode & char truncation


def make_read_file_tool(
    paths: WorkspacePaths,
    max_chars: int = DEFAULT_MAX_TOOL_OUTPUT_CHARS,
    context_hook: Optional[Callable[[str, str], str]] = None,
) -> ToolDefinition:
    """Create the workspace-scoped `read_file` tool definition."""

    def _read_file_handler(args: Dict[str, Any]) -> str:
        raw_path = args["path"]
        resolved = paths.resolve_path(raw_path, for_write=False)

        if not os.path.exists(resolved):
            return f"Error: file not found: {raw_path}"
        if os.path.isdir(resolved):
            return f"Error: '{raw_path}' is a directory, not a file."
        if not os.path.isfile(resolved):
            return f"Error: '{raw_path}' is not a regular file."

        try:
            with open(resolved, "rb") as handle:
                raw_bytes = handle.read(MAX_RAW_READ_BYTES + 1)
        except OSError as exc:
            return f"Error: could not read '{raw_path}': {exc}"

        hit_byte_cap = len(raw_bytes) > MAX_RAW_READ_BYTES
        if hit_byte_cap:
            raw_bytes = raw_bytes[:MAX_RAW_READ_BYTES]

        if b"\x00" in raw_bytes[:8192]:
            return f"Error: '{raw_path}' is a binary file and cannot be read as UTF-8 text."

        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return f"Error: '{raw_path}' is not valid UTF-8 text."

        output = truncate_output(text, max_chars=max_chars)
        if hit_byte_cap and "[output truncated:" not in output:
            output += "\n[output truncated: file exceeded maximum read size]"

        if context_hook is not None:
            output = context_hook(resolved, output)

        return output

    return ToolDefinition(
        name="read_file",
        description=(
            "Read a UTF-8 text file inside the project workspace and return its contents."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the file, relative to the project working directory.",
                }
            },
            "required": ["path"],
        },
        handler=_read_file_handler,
        requires_permission=False,
    )
