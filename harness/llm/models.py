"""Data structures representing Chat Completions messages, tool calls, and usage."""

from dataclasses import dataclass, field
import json
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class TokenUsage:
    """Token consumption reported by the provider for a single completion."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    @classmethod
    def from_dict(cls, raw: Any) -> Optional["TokenUsage"]:
        if not isinstance(raw, dict):
            return None
        try:
            prompt = int(raw.get("prompt_tokens") or 0)
            completion = int(raw.get("completion_tokens") or 0)
            total = int(raw.get("total_tokens") or (prompt + completion))
        except (TypeError, ValueError):
            return None
        return cls(
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=total,
        )


@dataclass(frozen=True)
class ToolCall:
    """A single function-calling request emitted by the assistant."""

    id: str
    name: str
    arguments: str
    type: str = "function"

    def to_dict(self) -> Dict[str, Any]:
        """Serialize back into strict Chat Completions wire format.

        Note: `function.arguments` MUST remain a JSON string when echoed back
        in conversation history, or strict providers return HTTP 400.
        """
        return {
            "id": self.id,
            "type": self.type,
            "function": {
                "name": self.name,
                "arguments": self.arguments,
            },
        }


@dataclass
class LLMResponse:
    """Normalized response returned by an OpenAI-compatible Chat Completions endpoint."""

    role: str = "assistant"
    content: Optional[str] = None
    tool_calls: List[ToolCall] = field(default_factory=list)
    finish_reason: Optional[str] = None
    usage: Optional[TokenUsage] = None
    model: Optional[str] = None

    @property
    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0

    def to_assistant_message(self) -> Dict[str, Any]:
        """Convert into a clean history message without non-standard provider fields."""
        msg: Dict[str, Any] = {
            "role": "assistant",
            "content": self.content,
        }
        if self.tool_calls:
            msg["tool_calls"] = [tc.to_dict() for tc in self.tool_calls]
        return msg


def normalize_content(raw_content: Any) -> Optional[str]:
    """Normalize provider message content (None, str, or content-part list)."""
    if raw_content is None:
        return None
    if isinstance(raw_content, str):
        return raw_content
    if isinstance(raw_content, list):
        parts: List[str] = []
        for item in raw_content:
            if isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts)
    return str(raw_content)


def normalize_arguments(raw_arguments: Any) -> str:
    """Ensure tool call arguments are stored as a JSON string.

    Standard providers send a JSON string, while some local engines (e.g. certain
    Ollama builds) occasionally send a pre-parsed JSON object.
    """
    if isinstance(raw_arguments, str):
        return raw_arguments
    if raw_arguments is None:
        return "{}"
    return json.dumps(raw_arguments)
