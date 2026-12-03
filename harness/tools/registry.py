"""Tool registration, JSON Schema export, argument validation, and safe dispatch."""

from dataclasses import dataclass
import json
from typing import Any, Callable, Dict, Iterable, List

from harness.utils.errors import HarnessError, ToolError

_JSON_TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
}


@dataclass(frozen=True)
class ToolDefinition:
    """Describes a callable tool and its JSON Schema parameters."""

    name: str
    description: str
    parameters: Dict[str, Any]
    handler: Callable[[Dict[str, Any]], str]
    requires_permission: bool = False

    def to_openai_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def validate_tool_arguments(schema: Dict[str, Any], args: Any, tool_name: str) -> Dict[str, Any]:
    """Validate parsed JSON arguments against the tool's object schema."""
    if not isinstance(args, dict):
        raise ToolError(
            f"Arguments for '{tool_name}' must be a JSON object, got {type(args).__name__}."
        )

    required = schema.get("required") or []
    for req_field in required:
        if req_field not in args or args[req_field] is None:
            raise ToolError(
                f"Missing required argument '{req_field}' for tool '{tool_name}'."
            )

    properties = schema.get("properties") or {}
    for key, value in args.items():
        if value is None or key not in properties:
            continue
        expected_type = properties[key].get("type")
        checker = _JSON_TYPE_CHECKS.get(expected_type)
        if checker is not None and not checker(value):
            raise ToolError(
                f"Invalid type for argument '{key}' in tool '{tool_name}': "
                f"expected {expected_type}, got {type(value).__name__}."
            )

    return args


class ToolRegistry:
    """Holds registered tools and executes LLM tool calls safely.

    By contract, `execute()` never lets an exception propagate into the agent loop:
    invalid JSON, unknown tool names, schema mismatches, security blocks, and OS
    errors are all converted into informative `Error: ...` strings so the model
    can inspect what went wrong and recover.
    """

    def __init__(self) -> None:
        self._tools: Dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Any:
        return self._tools.get(name)

    def names(self) -> List[str]:
        return list(self._tools.keys())

    def schemas(self, exclude: Iterable[str] = ()) -> List[Dict[str, Any]]:
        excluded = set(exclude)
        return [
            tool.to_openai_schema()
            for name, tool in self._tools.items()
            if name not in excluded
        ]

    def without(self, *excluded_names: str) -> "ToolRegistry":
        """Create a shallow copy of this registry omitting specific tools."""
        excluded = set(excluded_names)
        clone = ToolRegistry()
        for name, tool in self._tools.items():
            if name not in excluded:
                clone.register(tool)
        return clone

    def execute(self, name: str, arguments_json: str) -> str:
        """Parse, validate, and invoke a tool call, returning a string result."""
        tool = self._tools.get(name)
        if tool is None:
            available = ", ".join(self._tools.keys()) or "none"
            return f"Error: unknown tool '{name}'. Available tools: {available}."

        raw_json = arguments_json if arguments_json and arguments_json.strip() else "{}"
        try:
            parsed_args = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            return (
                f"Error: invalid JSON arguments for tool '{name}' "
                f"({exc.msg} at pos {exc.pos})."
            )

        try:
            validated_args = validate_tool_arguments(tool.parameters, parsed_args, name)
            result = tool.handler(validated_args)
            return result if isinstance(result, str) else str(result)
        except HarnessError as exc:
            msg = str(exc)
            if msg.lower().startswith("error:") or msg.lower().startswith("denied:"):
                return msg
            return f"Error: {msg}"
        except OSError as exc:
            return f"Error: {exc}"
        except Exception as exc:
            return f"Error executing tool '{name}': {exc}"
