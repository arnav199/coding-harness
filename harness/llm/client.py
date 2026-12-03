"""HTTP client for OpenAI-compatible Chat Completions providers."""

import http.client
import json
import socket
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from harness.config.settings import Settings
from harness.llm.models import (
    LLMResponse,
    TokenUsage,
    ToolCall,
    normalize_arguments,
    normalize_content,
)
from harness.utils.errors import LLMError
from harness.utils.logging import HarnessLogger, redact_secrets

# Contract rule: on HTTP 429, total retry wait must stay <= 5 seconds.
_RATE_LIMIT_DELAYS = (1.0, 2.0)


def _extract_error_detail(raw_body: str) -> str:
    """Extract a readable error message from a JSON or plain-text error body."""
    stripped = raw_body.strip()
    if not stripped:
        return "empty error response body"
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            err = parsed.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"])
            if isinstance(err, str):
                return err
            if parsed.get("message"):
                return str(parsed["message"])
    except ValueError:
        pass
    return stripped[:500]


def _status_hint(status: int) -> str:
    if status == 400:
        return "Bad Request (check message history or tool schema compatibility)"
    if status == 401:
        return "Unauthorized (invalid or missing LLM_API_KEY)"
    if status == 403:
        return "Forbidden (check API key permissions or provider region rules)"
    if status == 404:
        return "Not Found (check LLM_BASE_URL and LLM_MODEL)"
    if status == 429:
        return "Too Many Requests (rate limit reached)"
    if 500 <= status <= 599:
        return "Upstream LLM server error"
    return "API error"


class LLMClient:
    """Stateless HTTP adapter for Chat Completions endpoints.

    All provider-specific HTTP transport, header formatting, rate-limit retries,
    and JSON response parsing are isolated in this class so the agent loop only
    deals with normalized `LLMResponse` objects.
    """

    def __init__(
        self,
        settings: Settings,
        logger: Optional[HarnessLogger] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings
        self.logger = logger
        self._sleep = sleep_fn

    @property
    def endpoint(self) -> str:
        return f"{self.settings.base_url.rstrip('/')}/chat/completions"

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: Optional[float] = None,
    ) -> LLMResponse:
        """Send a Chat Completions request and return a validated LLMResponse."""
        if not messages:
            raise LLMError("Cannot send an LLM request with an empty messages list.")

        payload: Dict[str, Any] = {
            "model": self.settings.model,
            "messages": messages,
        }
        if tools:
            payload["tools"] = tools
        if temperature is not None:
            payload["temperature"] = temperature

        try:
            encoded_body = json.dumps(payload).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise LLMError(f"Failed to serialize request JSON: {exc}") from exc

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {self.settings.api_key}",
            # Explicit User-Agent avoids Cloudflare error 1010 on Groq / OpenRouter.
            "User-Agent": "coding-harness/1.0",
        }

        max_attempts = 1 + min(self.settings.max_retries, len(_RATE_LIMIT_DELAYS))
        raw_response_bytes: bytes = b""

        for attempt in range(max_attempts):
            request = urllib.request.Request(
                self.endpoint,
                data=encoded_body,
                headers=headers,
                method="POST",
            )
            try:
                with urllib.request.urlopen(
                    request, timeout=self.settings.http_timeout
                ) as response:
                    raw_response_bytes = response.read()
                break
            except urllib.error.HTTPError as http_err:
                status = http_err.code
                try:
                    err_body = http_err.read().decode("utf-8", errors="replace")
                except Exception:
                    err_body = ""
                detail = redact_secrets(
                    _extract_error_detail(err_body), [self.settings.api_key]
                )

                if status == 429 and attempt < max_attempts - 1:
                    delay = _RATE_LIMIT_DELAYS[attempt]
                    retry_after = http_err.headers.get("Retry-After") if http_err.headers else None
                    if retry_after:
                        try:
                            parsed_ra = float(retry_after)
                            if 0 < parsed_ra <= 2.0:
                                delay = parsed_ra
                        except ValueError:
                            pass
                    if self.logger:
                        self.logger.warn(
                            f"Rate limited (HTTP 429). Retrying in {delay:.1f}s "
                            f"(attempt {attempt + 2}/{max_attempts})..."
                        )
                    self._sleep(delay)
                    continue

                hint = _status_hint(status)
                raise LLMError(
                    f"HTTP {status} {hint}: {detail}",
                    status_code=status,
                    retryable=(status == 429 or 500 <= status <= 599),
                ) from http_err
            except (TimeoutError, socket.timeout) as timeout_err:
                raise LLMError(
                    f"Request to {self.endpoint} timed out after "
                    f"{self.settings.http_timeout:g}s.",
                    retryable=True,
                ) from timeout_err
            except urllib.error.URLError as url_err:
                reason = redact_secrets(str(url_err.reason), [self.settings.api_key])
                raise LLMError(
                    f"Could not reach LLM server at {self.endpoint}: {reason}",
                    retryable=True,
                ) from url_err
            except (http.client.HTTPException, OSError) as net_err:
                detail = redact_secrets(str(net_err), [self.settings.api_key])
                raise LLMError(
                    f"Network error talking to {self.endpoint}: {detail}",
                    retryable=True,
                ) from net_err

        return self._parse_response(raw_response_bytes)

    def _parse_response(self, raw_bytes: bytes) -> LLMResponse:
        """Decode and validate the JSON response body."""
        try:
            text_body = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise LLMError(
                f"LLM response was not valid UTF-8 text: {exc}"
            ) from exc

        try:
            data = json.loads(text_body)
        except json.JSONDecodeError as exc:
            preview = text_body[:200].replace("\n", " ")
            raise LLMError(
                f"Malformed JSON in LLM response ({exc.msg} at pos {exc.pos}): {preview!r}"
            ) from exc

        if not isinstance(data, dict):
            raise LLMError(
                f"Unexpected LLM response structure: expected JSON object, got {type(data).__name__}."
            )

        if "error" in data and "choices" not in data:
            detail = _extract_error_detail(text_body)
            raise LLMError(f"Provider returned error payload: {detail}")

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMError(
                "Unexpected LLM response structure: missing or empty 'choices' list."
            )

        first_choice = choices[0]
        if not isinstance(first_choice, dict):
            raise LLMError(
                "Unexpected LLM response structure: 'choices[0]' is not an object."
            )

        message = first_choice.get("message")
        if not isinstance(message, dict):
            raise LLMError(
                "Unexpected LLM response structure: 'choices[0].message' is missing or invalid."
            )

        role = str(message.get("role") or "assistant")
        content = normalize_content(message.get("content"))
        finish_reason = (
            str(first_choice["finish_reason"])
            if first_choice.get("finish_reason") is not None
            else None
        )

        parsed_calls: List[ToolCall] = []
        raw_tool_calls = message.get("tool_calls")
        if raw_tool_calls is not None:
            if not isinstance(raw_tool_calls, list):
                raise LLMError(
                    "Unexpected LLM response structure: 'message.tool_calls' must be a list."
                )
            for idx, raw_tc in enumerate(raw_tool_calls):
                if not isinstance(raw_tc, dict):
                    raise LLMError(
                        f"Malformed tool_call at index {idx}: expected object."
                    )
                fn_block = raw_tc.get("function")
                if not isinstance(fn_block, dict) or not fn_block.get("name"):
                    raise LLMError(
                        f"Malformed tool_call at index {idx}: missing 'function.name'."
                    )
                call_id = str(raw_tc.get("id") or f"call_{idx}")
                call_type = str(raw_tc.get("type") or "function")
                parsed_calls.append(
                    ToolCall(
                        id=call_id,
                        name=str(fn_block["name"]),
                        arguments=normalize_arguments(fn_block.get("arguments")),
                        type=call_type,
                    )
                )

        usage = TokenUsage.from_dict(data.get("usage"))
        if usage is not None and self.logger is not None:
            self.logger.token_usage(
                prompt_tokens=usage.prompt_tokens,
                completion_tokens=usage.completion_tokens,
                total_tokens=usage.total_tokens,
            )

        model_name = str(data["model"]) if data.get("model") is not None else None
        return LLMResponse(
            role=role,
            content=content,
            tool_calls=parsed_calls,
            finish_reason=finish_reason,
            usage=usage,
            model=model_name,
        )
