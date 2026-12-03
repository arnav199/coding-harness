#!/usr/bin/env python3
"""Command-line entry point for the AI Coding Harness (Phase 1)."""

import argparse
import os
import sys
from typing import Any, Dict, List, NoReturn, Optional

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from harness.config.settings import Settings  # noqa: E402
from harness.llm.client import LLMClient  # noqa: E402
from harness.security.paths import WorkspacePaths  # noqa: E402
from harness.tools.read_file import make_read_file_tool  # noqa: E402
from harness.tools.registry import ToolRegistry  # noqa: E402
from harness.utils.errors import ConfigError, HarnessError  # noqa: E402
from harness.utils.logging import HarnessLogger  # noqa: E402

DEFAULT_GREETING_PROMPT = "Say hello in one short sentence."


class _CLIUsageError(HarnessError):
    """Raised when command-line arguments are invalid."""


class _HarnessArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that raises a clean exception instead of exiting ungracefully."""

    def error(self, message: str) -> NoReturn:
        raise _CLIUsageError(message)


def build_parser() -> argparse.ArgumentParser:
    parser = _HarnessArgumentParser(
        prog="harness",
        description="Terminal-based AI coding assistant.",
    )
    parser.add_argument(
        "-p",
        "--prompt",
        dest="prompt",
        default=None,
        help="Run a single prompt in one-shot mode and exit.",
    )
    parser.add_argument(
        "--yes",
        "-y",
        dest="yes",
        action="store_true",
        help="Automatically approve file writes and command execution.",
    )
    return parser


def build_tool_registry(settings: Settings) -> ToolRegistry:
    paths = WorkspacePaths(settings.workspace_root)
    registry = ToolRegistry()
    registry.register(make_read_file_tool(paths))
    return registry


def main(argv: Optional[List[str]] = None) -> int:
    logger = HarnessLogger()
    try:
        parser = build_parser()
        args = parser.parse_args(argv if argv is not None else sys.argv[1:])

        settings = Settings.from_env(auto_approve=bool(args.yes))
        logger.register_secret(settings.api_key)

        registry = build_tool_registry(settings)
        tool_schemas = registry.schemas()
        client = LLMClient(settings=settings, logger=logger)

        prompt = args.prompt if args.prompt is not None else DEFAULT_GREETING_PROMPT
        messages: List[Dict[str, Any]] = [{"role": "user", "content": prompt}]

        response = client.chat(messages=messages, tools=tool_schemas)
        if response.has_tool_calls:
            messages.append(response.to_assistant_message())
            for call in response.tool_calls:
                logger.tool_call(call.name, call.arguments)
                tool_output = registry.execute(call.name, call.arguments)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": tool_output,
                    }
                )
            response = client.chat(messages=messages, tools=tool_schemas)

        print(response.content or "")
        return 0

    except _CLIUsageError as exc:
        logger.error(f"Invalid CLI arguments: {exc}")
        return 2
    except ConfigError as exc:
        logger.error(str(exc))
        return 1
    except HarnessError as exc:
        logger.error(str(exc))
        return 1
    except KeyboardInterrupt:
        logger.info("\nInterrupted.")
        return 130
    except Exception as exc:
        logger.error(f"Unexpected internal error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
