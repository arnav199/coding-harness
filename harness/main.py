#!/usr/bin/env python3
"""Command-line entry point and interactive REPL for the AI Coding Harness (Phase 5C)."""

import argparse
import os
import sys
from typing import Any, Callable, Dict, List, Mapping, NoReturn, Optional

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from harness.agent.context import ContextManager  # noqa: E402
from harness.agent.loop import agent_loop  # noqa: E402
from harness.agent.prompts import build_system_prompt  # noqa: E402
from harness.config.settings import Settings  # noqa: E402
from harness.instructions.agents_md import AgentsInstructionLoader  # noqa: E402
from harness.llm.client import LLMClient  # noqa: E402
from harness.security.paths import WorkspacePaths  # noqa: E402
from harness.security.permissions import PermissionManager  # noqa: E402
from harness.skills.loader import Skill, discover_skills  # noqa: E402
from harness.tools.read_file import make_read_file_tool  # noqa: E402
from harness.tools.registry import ToolRegistry  # noqa: E402
from harness.tools.run_command import make_run_command_tool  # noqa: E402
from harness.tools.run_subagent import make_run_subagent_tool  # noqa: E402
from harness.tools.use_skill import make_use_skill_tool  # noqa: E402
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
    paths: WorkspacePaths,
    settings: Settings,
    permissions: PermissionManager,
    skills: Mapping[str, Skill],
    agents_loader: AgentsInstructionLoader,
    client: LLMClient,
    logger: HarnessLogger,
) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(
        make_read_file_tool(
            paths=paths,
            context_hook=agents_loader.read_file_context_hook,
        )
    )
    registry.register(make_write_file_tool(paths, permissions))
    registry.register(
        make_run_command_tool(
            paths=paths,
            permissions=permissions,
            timeout_seconds=settings.command_timeout,
        )
    )
    registry.register(make_use_skill_tool(skills))
    agents_section = agents_loader.format_for_system_prompt()
    registry.register(
        make_run_subagent_tool(
            client=client,
            parent_registry=registry,
            system_prompt_builder=lambda child_reg: build_system_prompt(
                workspace_root=settings.workspace_root,
                tool_names=child_reg.names(),
                skills=skills,
                agents_md_section=agents_section,
                is_subagent=True,
            ),
            logger=logger,
            max_steps=min(settings.max_steps, 15),
        )
    )
    return registry


def format_help_text(skills: Optional[Mapping[str, Skill]] = None) -> str:
    lines = [
        "Commands:",
        "  /help     - Show available slash commands and skills",
        "  /clear    - Clear conversation history (keeps system prompt)",
        "  /compact  - Summarize older turns to reduce context usage",
        "  /tokens   - Display estimated context size and session API token usage",
        "  /exit     - Exit the coding harness",
    ]
    if skills:
        lines.append("Skills:")
        for name in sorted(skills.keys()):
            lines.append(f"  /{name} - {skills[name].description}")
    return "\n".join(lines)


def handle_input_line(
    raw_line: str,
    messages: List[Dict[str, Any]],
    client: LLMClient,
    registry: ToolRegistry,
    logger: HarnessLogger,
    max_steps: int,
    skills: Optional[Mapping[str, Skill]] = None,
    context_manager: Optional[ContextManager] = None,
) -> str:
    """Process one line of user input (slash command, skill, or prompt)."""
    stripped = raw_line.strip()
    if not stripped:
        return ACTION_CONTINUE

    active_skills = skills or {}
    ctx_mgr = context_manager or ContextManager(
        context_limit=client.settings.context_limit,
        client=client,
        logger=logger,
    )
    user_message_text = stripped

    if stripped.startswith("/"):
        cmd_token, _, rest = stripped.partition(" ")
        if cmd_token == "/exit":
            return ACTION_EXIT
        if cmd_token == "/clear":
            del messages[1:]
            print("Conversation cleared.", flush=True)
            return ACTION_CONTINUE
        if cmd_token == "/help":
            print(format_help_text(active_skills), flush=True)
            return ACTION_CONTINUE
        if cmd_token == "/tokens":
            est = ctx_mgr.estimate_tokens(messages)
            print(
                f"Context estimate: ~{est} / {ctx_mgr.context_limit} tokens "
                f"({len(messages)} messages, {ctx_mgr.compaction_count} compactions)\n"
                f"Session API usage: {logger.session_prompt_tokens} in, "
                f"{logger.session_completion_tokens} out, "
                f"{logger.session_total_tokens} total ({logger.request_count} requests)",
                flush=True,
            )
            return ACTION_CONTINUE
        if cmd_token == "/compact":
            did_compact, before, after = ctx_mgr.maybe_compact(messages, force=True)
            if did_compact:
                print(
                    f"Compacted conversation: ~{before} -> ~{after} estimated tokens.",
                    flush=True,
                )
            else:
                print(
                    f"Nothing to compact (~{before} estimated tokens).",
                    flush=True,
                )
            return ACTION_CONTINUE

        skill_name = cmd_token[1:]
        if skill_name in active_skills:
            user_message_text = active_skills[skill_name].render(rest.strip())
        else:
            print(f"Unknown command: {cmd_token}", flush=True)
            return ACTION_CONTINUE

    messages.append({"role": "user", "content": user_message_text})
    ctx_mgr.maybe_compact(messages, force=False)

    reply = agent_loop(
        messages=messages,
        client=client,
        registry=registry,
        logger=logger,
        max_steps=max_steps,
        post_step_hook=ctx_mgr.mid_loop_compaction_hook,
    )
    print(reply, flush=True)
    return ACTION_CONTINUE


def run_repl(
    messages: List[Dict[str, Any]],
    client: LLMClient,
    registry: ToolRegistry,
    logger: HarnessLogger,
    max_steps: int,
    skills: Optional[Mapping[str, Skill]] = None,
    context_manager: Optional[ContextManager] = None,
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
            skills=skills,
            context_manager=context_manager,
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

        paths = WorkspacePaths(settings.workspace_root)
        skills = discover_skills(paths, logger=logger)
        agents_loader = AgentsInstructionLoader(paths, logger=logger)
        permissions = PermissionManager(
            auto_approve=settings.auto_approve,
            line_reader=lambda: read_stdin_line(""),
        )
        client = LLMClient(settings=settings, logger=logger)
        context_manager = ContextManager(
            context_limit=settings.context_limit,
            client=client,
            logger=logger,
        )
        registry = build_tool_registry(
            paths=paths,
            settings=settings,
            permissions=permissions,
            skills=skills,
            agents_loader=agents_loader,
            client=client,
            logger=logger,
        )

        system_prompt = build_system_prompt(
            workspace_root=settings.workspace_root,
            tool_names=registry.names(),
            skills=skills,
            agents_md_section=agents_loader.format_for_system_prompt(),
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
                skills=skills,
                context_manager=context_manager,
            )
            return 0

        return run_repl(
            messages=messages,
            client=client,
            registry=registry,
            logger=logger,
            max_steps=settings.max_steps,
            skills=skills,
            context_manager=context_manager,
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
