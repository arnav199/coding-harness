"""User approval gate for state-changing and high-risk tool operations."""

import sys
from typing import Callable, Optional, TextIO


def _default_stdin_reader() -> Optional[str]:
    line = sys.stdin.readline()
    return None if line == "" else line


class PermissionManager:
    """Requests explicit user approval before modifying files or running commands.

    Security properties:
    - Default-deny: anything other than `y` / `yes` (case-insensitive) denies.
    - Safe on EOF: closed or exhausted stdin denies rather than hanging or approving.
    - Shared stdin stream: uses the same line reader as REPL chat mode so piped
      conversations never lose buffered lines.
    - Explicit automation override: `auto_approve=True` corresponds only to `--yes`.
    """

    def __init__(
        self,
        auto_approve: bool = False,
        line_reader: Optional[Callable[[], Optional[str]]] = None,
        prompt_stream: Optional[TextIO] = None,
    ) -> None:
        self.auto_approve = auto_approve
        self._line_reader: Callable[[], Optional[str]] = (
            line_reader if line_reader is not None else _default_stdin_reader
        )
        self._prompt_stream: TextIO = (
            prompt_stream if prompt_stream is not None else sys.stderr
        )

    def approve(self, operation: str, target_summary: str) -> bool:
        """Ask the user whether `operation` on `target_summary` may proceed."""
        if self.auto_approve:
            return True

        prompt = f"Allow {operation}: {target_summary} ? [y/N] "
        self._prompt_stream.write(prompt)
        self._prompt_stream.flush()

        answer = self._line_reader()
        if answer is None:
            return False

        normalized = answer.strip().lower()
        return normalized in ("y", "yes")
