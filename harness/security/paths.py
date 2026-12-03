"""Workspace filesystem boundary enforcement and secret-file protection."""

import os
from typing import FrozenSet

from harness.utils.errors import SecurityError

DEFAULT_MAX_TOOL_OUTPUT_CHARS = 10_000

_SAFE_ENV_TEMPLATES: FrozenSet[str] = frozenset(
    {
        ".env.example",
        ".env.sample",
        ".env.template",
        ".env.dist",
    }
)

_SENSITIVE_FILENAMES: FrozenSet[str] = frozenset(
    {
        ".env",
        ".netrc",
        ".npmrc",
        ".pypirc",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
        "id_dsa",
    }
)

_SENSITIVE_EXTENSIONS: FrozenSet[str] = frozenset(
    {
        ".pem",
        ".key",
        ".pfx",
        ".p12",
    }
)


def truncate_output(
    text: str,
    max_chars: int = DEFAULT_MAX_TOOL_OUTPUT_CHARS,
) -> str:
    """Truncate oversized tool output so a single tool call cannot flood context."""
    if len(text) <= max_chars:
        return text
    omitted = len(text) - max_chars
    return f"{text[:max_chars]}\n[output truncated: {omitted} more characters]"


def _is_sensitive_filename(filename: str) -> bool:
    lower_name = filename.lower()
    if lower_name in _SAFE_ENV_TEMPLATES:
        return False
    if lower_name in _SENSITIVE_FILENAMES:
        return True
    if lower_name.startswith(".env."):
        return True
    _, ext = os.path.splitext(lower_name)
    if ext in _SENSITIVE_EXTENSIONS:
        return True
    return False


class WorkspacePaths:
    """Validates and canonicalizes paths within a single workspace directory.

    Defends against:
    1. Relative path traversal (`../../etc/passwd`, `..\\..\\Windows\\win.ini`).
    2. Cross-drive / UNC path escapes on Windows.
    3. Symbolic-link and directory-junction escapes outside the workspace.
    4. Default exposure of `.env` and private key files.
    5. Modification of `.git/` metadata or hooks (`for_write=True`).
    """

    def __init__(self, workspace_root: str, allow_secrets: bool = False) -> None:
        if not workspace_root:
            raise ValueError("workspace_root must be a non-empty path.")
        self.root = os.path.realpath(os.path.abspath(workspace_root))
        self.allow_secrets = allow_secrets

    def _is_within_root(self, real_candidate: str) -> bool:
        try:
            common = os.path.commonpath([self.root, real_candidate])
        except ValueError:
            # Raised on Windows when paths are on different drives or mix UNC/drive.
            return False
        return os.path.normcase(common) == os.path.normcase(self.root)

    def resolve_path(self, raw_path: str, for_write: bool = False) -> str:
        """Resolve `raw_path` inside the workspace or raise `SecurityError`."""
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise SecurityError("File path must be a non-empty string.")
        if "\x00" in raw_path:
            raise SecurityError("Invalid file path: null byte detected.")

        cleaned = raw_path.strip()
        if os.path.isabs(cleaned):
            candidate = os.path.abspath(cleaned)
        else:
            candidate = os.path.abspath(os.path.join(self.root, cleaned))

        # First check lexical containment before following symlinks, then check
        # canonical `realpath` after resolving all symlinks/junctions along the path.
        real_target = os.path.realpath(candidate)
        if not self._is_within_root(real_target):
            raise SecurityError(
                f"Access denied: path '{raw_path}' resolves outside the active workspace."
            )

        rel = os.path.relpath(real_target, self.root)
        parts = [p for p in rel.replace("\\", "/").split("/") if p and p != "."]

        if for_write and any(p.lower() == ".git" for p in parts):
            raise SecurityError(
                f"Access denied: modifying '.git' internals ('{raw_path}') is blocked for safety."
            )

        if not self.allow_secrets and parts:
            leaf = parts[-1]
            if _is_sensitive_filename(leaf):
                raise SecurityError(
                    f"Access denied: '{raw_path}' is a protected secret/credential file."
                )

        return real_target

    def relpath(self, resolved_path: str) -> str:
        """Return clean forward-slash workspace-relative path for display."""
        try:
            rel = os.path.relpath(resolved_path, self.root)
            return rel.replace("\\", "/")
        except ValueError:
            return resolved_path
