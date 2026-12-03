"""Implementation of the permission-gated `write_file` tool."""

import os
from typing import Any, Dict

from harness.security.paths import WorkspacePaths
from harness.security.permissions import PermissionManager
from harness.tools.registry import ToolDefinition


def make_write_file_tool(
    paths: WorkspacePaths,
    permissions: PermissionManager,
) -> ToolDefinition:
    """Create the workspace-scoped, permission-gated `write_file` tool."""

    def _write_file_handler(args: Dict[str, Any]) -> str:
        raw_path: str = args["path"]
        content: str = args["content"]

        # Enforce workspace, symlink, secret-file, and `.git` guards BEFORE asking user.
        resolved = paths.resolve_path(raw_path, for_write=True)
        if os.path.isdir(resolved):
            return f"Error: '{raw_path}' is an existing directory, cannot overwrite as a file."

        rel_display = paths.relpath(resolved)
        if not permissions.approve(
            "write_file",
            f"{rel_display} ({len(content)} characters)",
        ):
            return f"Denied: the user denied permission to write '{rel_display}'."

        parent_dir = os.path.dirname(resolved)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
            # Re-verify canonical path after directory creation to guard against TOCTOU races.
            resolved = paths.resolve_path(raw_path, for_write=True)

        newline_mode = "" if "\r\n" in content else "\n"
        try:
            with open(resolved, "w", encoding="utf-8", newline=newline_mode) as handle:
                handle.write(content)
        except OSError as exc:
            return f"Error: could not write '{rel_display}': {exc}"

        return f"Wrote {len(content)} characters to {rel_display}."

    return ToolDefinition(
        name="write_file",
        description=(
            "Create a new text file or overwrite an existing text file inside the "
            "project workspace, creating parent folders if needed."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the file, relative to the project working directory.",
                },
                "content": {
                    "type": "string",
                    "description": "Complete text content to write into the file.",
                },
            },
            "required": ["path", "content"],
        },
        handler=_write_file_handler,
        requires_permission=True,
    )
