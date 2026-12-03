#!/usr/bin/env python3
"""Command-line entry point and interactive REPL for the AI Coding Harness (Phase 3)."""

import argparse
import os
import sys
from typing import Any, Callable, Dict, List, NoReturn, Optional

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from harness.agent.loop import agent_loop  # noqa: E402
from harness.agent.prompts import build_system_prompt  # noqa: E402
from harness.config.settings import Settings  # noqa: E402
from harness.llm.client import LLMClient  # noqa: E402
from harness.security.paths import WorkspacePaths  # noqa: E402
from harness.security.permissions import PermissionManager  # noqa: E402
from harness.tools.read_file import make_read_file_tool  # noqa: E402
from harness.tools.registry import ToolRegistry  # noqa: E402
from harness.tools.run_command import make_run_command_tool  # noqa: E402
from harness.tools.write_file import make_write_file_tool  # noqa: E402
from harness.utils.errors import ConfigError, HarnessError  # noqa: E402
from harness.utils.logging import HarnessLogger  # noqa: E402

ACTION_CONTINUE = "continue"
ACTION_EXIT = "exit"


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
        help="Run a single prompt or slash command in one-shot mode and exit.",
    )
    parser.add_argument(
        "--yes",
        "-y",
        dest="yes",
        action="store_true",
        help="Automatically approve file writes and command execution.",
    )
    return parser


def read_stdin_line(prompt_prefix: str = "") -> Optional[str]:
    """Read a single line from sys.stdin, returning None on EOF."""
    if prompt_prefix and sys.stdin.isatty():
        sys.stdout.write(prompt_prefix)
        sys.stdout.flush()
    line = sys.stdin.readline()
    if line == "":
        return None
    return line


def build_tool_registry(
    settings: Settings,
    permissions: PermissionManager,
) -> ToolRegistry:
    paths = WorkspacePaths(settings.workspace_root)
    registry = ToolRegistry()
    registry.register(make_read_file_tool(paths))
    registry.register(make_write_file_tool(paths, permissions))
    registry.register(
        make_run_command_tool(
            paths=paths,
            permissions=permissions,
            timeout_seconds=settings.command_timeout,
        )
    )
    return registry


def format_help_text() -> str:
    return (
        "Commands:\n"
        "  /help   - Show available slash commands\n"
        "  /clear  - Clear conversation history (keeps system prompt)\n"
        "  /exit   - Exit the coding harness"
    )


def handle_input_line(
    raw_line: str,
    messages: List[Dict[str, Any]],
    client: LLMClient,
    registry: ToolRegistry,
    logger: HarnessLogger,
    max_steps: int,
) -> str:
    """Process one line of user input (slash command or prompt) in both CLI modes."""
    stripped = raw_line.strip()
    if not stripped:
        return ACTION_CONTINUE

    if stripped.startswith("/"):
        cmd_token, _, _rest = stripped.partition(" ")
        if cmd_token == "/exit":
            return ACTION_EXIT
        if cmd_token == "/clear":
            del messages[1:]
            print("Conversation cleared.", flush=True)
            return ACTION_CONTINUE
        if cmd_token == "/help":
            print(format_help_text(), flush=True)
            return ACTION_CONTINUE

        print(f"Unknown command: {cmd_token}", flush=True)
        return ACTION_CONTINUE

    messages.append({"role": "user", "content": stripped})
    reply = agent_loop(
        messages=messages,
        client=client,
        registry=registry,
        logger=logger,
        max_steps=max_steps,
    )
    print(reply, flush=True)
    return ACTION_CONTINUE


def run_repl(
    messages: List[Dict[str, Any]],
    client: LLMClient,
    registry: ToolRegistry,
    logger: HarnessLogger,
    max_steps: int,
    line_reader: Optional[Callable[[], Optional[str]]] = None,
) -> int:
    """Run interactive/piped chat mode until `/exit` or EOF."""
    reader = line_reader or (lambda: read_stdin_line("> "))
    while True:
        raw_line = reader()
        if raw_line is None:
            return 0
        if not raw_line.strip():
            continue
        outcome = handle_input_line(
            raw_line=raw_line,
            messages=messages,
            client=client,
            registry=registry,
            logger=logger,
            max_steps=max_steps,
        )
        if outcome == ACTION_EXIT:
            return 0


def main(argv: Optional[List[str]] = None) -> int:
    logger = HarnessLogger()
    try:
        parser = build_parser()
        args = parser.parse_args(argv if argv is not None else sys.argv[1:])

        settings = Settings.from_env(auto_approve=bool(args.yes))
        logger.register_secret(settings.api_key)

        permissions = PermissionManager(
            auto_approve=settings.auto_approve,
            line_reader=lambda: read_stdin_line(""),
        )
        registry = build_tool_registry(settings, permissions)
        client = LLMClient(settings=settings, logger=logger)

        system_prompt = build_system_prompt(
            workspace_root=settings.workspace_root,
            tool_names=registry.names(),
        )
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
        ]

        if args.prompt is not None:
            handle_input_line(
                raw_line=args.prompt,
                messages=messages,
                client=client,
                registry=registry,
                logger=logger,
                max_steps=settings.max_steps,
            )
            return 0

        return run_repl(
            messages=messages,
            client=client,
            registry=registry,
            logger=logger,
            max_steps=settings.max_steps,
        )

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
