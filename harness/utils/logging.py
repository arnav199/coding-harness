"""Structured stderr diagnostics, token tracking, and secret redaction."""

import re
import sys
from typing import List, Optional, Sequence, TextIO

_BEARER_RE = re.compile(r"(Bearer\s+)([^\s\"']+)", re.IGNORECASE)


def redact_secrets(text: str, secrets: Sequence[str] = ()) -> str:
    """Redact Bearer tokens and explicit secret strings from log/error text."""
    if not text:
        return text
    redacted = _BEARER_RE.sub(r"\1[REDACTED]", text)
    for secret in secrets:
        if secret and len(secret) >= 6:
            redacted = redacted.replace(secret, "[REDACTED]")
    return redacted


class HarnessLogger:
    """Writes diagnostic traces and token usage to stderr, keeping stdout clean.

    Keeping operational telemetry on stderr ensures programs or tests reading stdout
    receive the assistant's answers without log noise, while never leaking API keys.
    """

    def __init__(
        self,
        stream: Optional[TextIO] = None,
        secrets: Sequence[str] = (),
        quiet: bool = False,
    ) -> None:
        self._stream: TextIO = stream if stream is not None else sys.stderr
        self._secrets: List[str] = [s for s in secrets if s]
        self.quiet = quiet
        self.session_prompt_tokens = 0
        self.session_completion_tokens = 0
        self.session_total_tokens = 0
        self.request_count = 0

    def register_secret(self, secret: str) -> None:
        """Register an additional secret value to scrub from future messages."""
        if secret and secret not in self._secrets:
            self._secrets.append(secret)

    def _write(self, line: str) -> None:
        safe = redact_secrets(line, self._secrets)
        print(safe, file=self._stream, flush=True)

    def info(self, message: str) -> None:
        if not self.quiet:
            self._write(message)

    def warn(self, message: str) -> None:
        self._write(f"Warning: {message}")

    def error(self, message: str) -> None:
        self._write(f"Error: {message}")

    def tool_call(self, name: str, arguments_json: str) -> None:
        """Log a concise trace line whenever the model invokes a tool."""
        if not self.quiet:
            preview = arguments_json if len(arguments_json) <= 200 else arguments_json[:197] + "..."
            self._write(f"  -> {name}({preview})")

    def token_usage(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
    ) -> None:
        """Record request token counts and write a summary line to stderr."""
        self.request_count += 1
        self.session_prompt_tokens += max(0, prompt_tokens)
        self.session_completion_tokens += max(0, completion_tokens)
        self.session_total_tokens += max(0, total_tokens)
        if not self.quiet:
            self._write(
                f"[tokens: {prompt_tokens} in, {completion_tokens} out, {total_tokens} total]"
            )
