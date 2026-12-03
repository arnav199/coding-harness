# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.0.0] - 2026-12-03

### Added
- **Modular Python Package (`harness/`):** Complete standard-library AI coding assistant across `config`, `llm`, `agent`, `tools`, `security`, `skills`, `instructions`, and `utils`.
- **Phase 0 (`PR 01`):** `Settings.from_env()` with OS-first `.env` precedence, `LLMClient` for OpenAI-compatible Chat Completions providers, bounded HTTP 429 retries, structured HTTP/network/JSON error handling, `stderr` token telemetry, and secret redaction.
- **Phase 1 (`PR 02`):** `ToolRegistry` with JSON Schema validation, `WorkspacePaths` canonical path confinement, and `read_file` tool.
- **Phase 2 (`PR 03`):** Iterative `agent_loop()` with sequential & parallel tool execution, `MAX_STEPS` protection, environment-aware system prompt, REPL chat mode, one-shot `-p` mode, and `/help`, `/clear`, `/exit` slash commands.
- **Phase 3 (`PR 04`):** `write_file` and `run_command` tools, `PermissionManager` (`[y/N]`, default-deny, `--yes` override), `LLM_COMMAND_TIMEOUT` enforcement, Windows NT Job Object + POSIX process-group child termination, `LLM_API_KEY` subprocess scrubbing, and 10,000-character output truncation.
- **Phase 4 (`PR 05`):** Progressive-disclosure `SKILL.md` parser/loader, `/<skill> [args]` user invocation, `use_skill` tool, and bundled workspace skills (`explain-code`, `write-tests`, `project-stats` with script, `security-audit`).
- **Phase 5A (`PR 06`):** Isolated `run_subagent(task)` tool with fresh history and double-layer recursion prevention.
- **Phase 5B (`PR 07`):** Root and nested `AGENTS.md` discovery (`AgentsInstructionLoader`) with scope precedence, contextual read hooks, and untrusted-content framing.
- **Phase 5C (`PR 08`):** `ContextManager` token estimation, turn-safe LLM summarization with deterministic fallback, mid-loop compaction hook, and `/tokens` + `/compact` slash commands.
- **Security & Testing (`PR 09`):** NTFS Alternate Data Stream, Windows reserved DOS device, and `.git/` read/write guards; 42 unit, adversarial security, E2E playground integration, and opt-in live-provider tests alongside all 57 passing contract tests.
- **Documentation (`PR 00`, `PR 10`):** `README.md`, `docs/ARCHITECTURE.md`, `docs/SETUP.md`, `docs/DEVELOPMENT.md`, `docs/SECURITY.md`, `docs/API_REFERENCE.md`, `docs/LEARNING_GUIDE.md`, `docs/PULL_REQUESTS.md`, `CONTRIBUTING.md`, and GitHub issue/PR templates.
