"""Custom exception hierarchy for the coding harness.

Separating operational error classes allows the CLI and agent loop to distinguish
configuration mistakes, upstream LLM failures, security blocks, and recoverable
tool errors without leaking raw Python stack traces to the terminal.
"""

from typing import Optional


class HarnessError(Exception):
    """Base exception for all expected errors raised inside the harness."""


class ConfigError(HarnessError):
    """Raised when required environment or CLI configuration is missing or invalid."""


class LLMError(HarnessError):
    """Raised when an LLM API request fails or returns an invalid payload."""

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class SecurityError(HarnessError):
    """Raised when an operation violates workspace, secret, or permission boundaries."""


class ToolError(HarnessError):
    """Raised when a tool call has invalid arguments or fails during execution."""
