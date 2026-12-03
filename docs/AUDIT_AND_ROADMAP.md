# Repository Audit, Gap Analysis & Implementation Roadmap

## 1. Repository Audit Summary

Before writing any application code, every directory and file in `coding-harness` was inspected:

| Path | Current State | Assessment |
|---|---|---|
| `README.md` | Student workshop instructions & quick start | Needs upgrade in PR 10 into a comprehensive engineering homepage while retaining phase links |
| `.env.example` | Sample provider blocks (Groq, Gemini, OpenRouter, Ollama) | Well-structured; preserve and document optional timeout/context variables |
| `.gitignore` | Basic `.env`, `__pycache__/`, `node_modules/`, organizer rules | Enhanced in PR 00 to cover `.env.*` (except `.env.example`), virtualenvs, caches, keys, temp files |
| `harness.example.json` | `{"command": ["python", "harness/main.py"]}` | Preserve unchanged; create `harness.json` for test runner execution |
| `starter/python/main.py` | 119-line Phase 0 skeleton (single hardcoded prompt, no CLI parsing, no HTTP/network error handling, no token stderr output) | **Preserve untouched** as reference starter; build modular implementation in `harness/` |
| `starter/javascript/index.js` | 117-line Node.js Phase 0 skeleton | **Preserve untouched** |
| `docs/contract.md` | Exact black-box behavioral contract checked by `tests/run.py` | Authoritative specification for CLI flags, stdin/stdout, JSON payloads, tools, permissions, skills, and Phase 5 |
| `docs/phase-0.md` .. `phase-5.md`, `primer.md`, `glossary.md`, `troubleshooting.md`, `setup.md` | Educational phase guides | Preserve pedagogical value; add full engineering documentation suite in PR 10 |
| `examples/playground/` | Deliberately buggy `calc.py` & `utils.py` + `unittest` suites | Preserve untouched (used for manual and automated integration testing) |
| `examples/skills/` | Sample `explain`, `project-stats` (with `scripts/stats.py`), and `write-tests` skills | Preserve; add `skills/` in workspace (`explain-code`, `write-tests`, `project-stats`, `security-audit`) in PR 05 |
| `tests/run.py`, `cases.py`, `mock_server.py`, `framework.py` | Offline stdlib test harness with 46 black-box tests across Phases 0–5 | **Preserve untouched**; supplement with modular unit, security, and integration test suites |

---

## 2. Gap Analysis by Phase

### Starter Baseline (`starter/python/main.py`)
- Passes only 4 of 8 Phase 0 tests (`POST /chat/completions`, `Authorization: Bearer`, `model` field, `stdout` reply on default prompt).
- Fails `-p` prompt argument handling, HTTP 401/4xx/5xx error handling (crashes with `Traceback`), HTTP 429 rate-limit retry/reporting, network unreachable handling, malformed JSON / unexpected schema handling, and stderr token usage reporting.
- Contains zero implementation for Phases 1–5, modular separation, workspace security boundaries, or unit/security tests.

### Required Capabilities Across Phases 0–5
1. **Phase 0 (LLM Communication & Config)**:
   - `.env` loader preserving OS environment precedence (`os.environ` always wins over `.env`).
   - Provider-agnostic OpenAI-compatible Chat Completions HTTP client (`urllib.request`, zero external dependencies).
   - Bounded retry on HTTP 429 (`<= 5s` total backoff per `docs/contract.md`), clean `LLMError` reporting with status codes on 4xx/5xx, network/timeout error handling, malformed JSON & schema validation, token usage logging to `stderr`.
2. **Phase 1 (Tool Registry & `read_file`)**:
   - JSON Schema tool definitions and `ToolRegistry` dispatch.
   - Workspace boundary canonicalization (`realpath` + `commonpath`), path traversal & symlink escape prevention, sensitive secret file protection (`.env`, private keys).
   - Assistant `tool_calls` echo sanitization (keeping `role`, `content`, `tool_calls` with string `arguments`) and `role: "tool"` response messages.
3. **Phase 2 (Iterative Agent Loop & REPL)**:
   - `agent_loop()` supporting sequential and parallel tool calls, graceful tool error recovery (`Error: ...` returned to model), `MAX_STEPS` cap (`20`).
   - System prompt with OS and working directory context.
   - Interactive/piped REPL chat mode with persistent history, clean EOF handling, unified `-p` execution, and `/help`, `/clear`, `/exit` slash commands.
4. **Phase 3 (File Writing, Command Execution & Permissions)**:
   - `write_file(path, content)` with workspace & `.git`/secret write protection and parent directory creation.
   - `run_command(command)` running in workspace `cwd` with `stdin=DEVNULL`, `LLM_COMMAND_TIMEOUT` enforcement, cross-platform process-tree termination (`taskkill /F /T` on Windows, `os.killpg` on POSIX), combined exit code + stdout + stderr, and 10,000-char output truncation.
   - Explicit `[y/N]` user approval gate via shared stdin reader, default-deny on `n`/other/EOF, and `--yes` automation flag.
5. **Phase 4 (Skills System)**:
   - Discovery of `skills/*/SKILL.md` with YAML-style frontmatter parsing and symlink boundary checks.
   - Progressive disclosure: only `name` + `description` in system prompt; full body + `Skill folder: skills/<folder>` + `$ARGUMENTS` substitution loaded on `/skill-name [args]` or `use_skill(name)`.
   - Bundled example skills: `explain-code`, `write-tests`, `project-stats` (with script), and `security-audit`.
6. **Phase 5A (`run_subagent`)**:
   - Fresh-history child `agent_loop` for isolated research/subtasks, returning only the concise final answer.
   - Excludes `run_subagent` from child tool definitions and execution registry to prevent recursive spawning while preserving parent security/permission boundaries.
7. **Phase 5B (`AGENTS.md` Instructions)**:
   - Discovery of root and nested `AGENTS.md` files within workspace boundaries, deterministic precedence, size caps, and untrusted-content framing so repository notes never override system safety policies.
8. **Phase 5C (Context Compaction)**:
   - Approximate token tracking (`LLM_CONTEXT_LIMIT`, default `100000`), turn-group boundary splitting (never orphaning `tool_calls` from `tool` results), LLM-driven summarization of older turns with deterministic fallback on failure, preserving system prompt + recent context + newest user message, plus `/tokens` and `/compact` commands.

---

## 3. Target Modular Architecture

```text
harness/
├── __init__.py
├── main.py                  # CLI parser, slash command router, REPL & one-shot entrypoint
├── config/
│   ├── __init__.py
│   └── settings.py          # .env loader (env-first precedence) & validated Settings
├── llm/
│   ├── __init__.py
│   ├── models.py            # Typed structures for ToolCall, LLMResponse, TokenUsage
│   └── client.py            # Chat Completions HTTP client, 429 retry, error normalization
├── agent/
│   ├── __init__.py
│   ├── prompts.py           # System prompt assembly (OS, cwd, tools, skills, AGENTS.md)
│   ├── context.py           # Token estimation, atomic turn grouping, context compaction
│   └── loop.py              # Iterative agent_loop(), step guard, tool call orchestration
├── tools/
│   ├── __init__.py
│   ├── registry.py          # Tool schema registration, JSON arg parsing & validation
│   ├── read_file.py         # Workspace-confined, secret-aware text file reader
│   ├── write_file.py        # Permission-gated, workspace-confined file writer
│   ├── run_command.py       # Permission-gated shell command tool
│   ├── use_skill.py         # On-demand skill loader tool
│   └── run_subagent.py      # Fresh-context subagent delegation tool
├── security/
│   ├── __init__.py
│   ├── paths.py             # Realpath confinement, symlink & secret-file guards
│   ├── permissions.py       # Shared stdin [y/N] prompt, --yes bypass, EOF default-deny
│   └── execution.py         # Timeout-enforced subprocess runner with process-tree cleanup
├── skills/
│   ├── __init__.py
│   ├── parser.py            # Frontmatter splitter & $ARGUMENTS renderer
│   └── loader.py            # Workspace skill discovery & resource enumeration
├── instructions/
│   ├── __init__.py
│   └── agents_md.py         # Root & nested AGENTS.md loader with trust boundaries
└── utils/
    ├── __init__.py
    ├── errors.py            # HarnessError, ConfigError, LLMError, SecurityError, ToolError
    └── logging.py           # Stderr diagnostics, token usage tracker, secret redaction
```

---

## 4. Stacked Pull Request Dependency Chart

All branches are stacked sequentially off `main` (`main` remains untouched until explicit review/merge approval):

```mermaid
flowchart TD
    MAIN["main (upstream starter baseline)"]
    PR00["PR 00: docs/repo-audit-plan<br/>Audit, roadmap, .gitignore, harness.json"]
    PR01["PR 01: feature/phase-0-llm-client<br/>Config, .env precedence, LLM HTTP client, Phase 0 CLI"]
    PR02["PR 02: feature/phase-1-tools<br/>Workspace path security, ToolRegistry, read_file"]
    PR03["PR 03: feature/phase-2-agent-loop<br/>agent_loop, system prompt, REPL chat, slash commands"]
    PR04["PR 04: feature/phase-3-execution-safety<br/>Permissions, process-tree runner, write_file, run_command"]
    PR05["PR 05: feature/phase-4-skills<br/>SKILL.md parser/loader, progressive disclosure, use_skill"]
    PR06["PR 06: feature/phase-5a-subagents<br/>Isolated run_subagent without recursion"]
    PR07["PR 07: feature/phase-5b-agents-md<br/>Root & nested AGENTS.md with trust boundaries"]
    PR08["PR 08: feature/phase-5c-context-compaction<br/>Token tracking, turn-safe LLM compaction, /tokens, /compact"]
    PR09["PR 09: security/hardening<br/>Adversarial security suite & E2E integration tests"]
    PR10["PR 10: docs/final-documentation<br/>README, ARCHITECTURE, SETUP, SECURITY, API, LEARNING_GUIDE, templates"]

    MAIN --> PR00 --> PR01 --> PR02 --> PR03 --> PR04 --> PR05 --> PR06 --> PR07 --> PR08 --> PR09 --> PR10
```

---

## 5. Implementation Progress Tracker

| PR | Branch | Scope | Contract Tests | Unit / Security Tests | Status |
|---|---|---|---|---|---|
| PR 00 | `docs/repo-audit-plan` | Repository audit, architecture plan, `.gitignore`, `harness.json` | Baseline audited | N/A (planning PR) | Completed |
| PR 01 | `feature/phase-0-llm-client` | Phase 0 LLM client & configuration | 8/8 passed | 8/8 passed | Completed |
| PR 02 | `feature/phase-1-tools` | Phase 1 `ToolRegistry`, path security, `read_file` | 13/13 passed | 14/14 passed | Completed |
| PR 03 | `feature/phase-2-agent-loop` | Phase 2 `agent_loop`, chat REPL, slash commands | 25/25 passed | 18/18 passed | Completed |
| PR 04 | `feature/phase-3-execution-safety` | Phase 3 `write_file`, `run_command`, permissions | 39/39 passed | 22/22 passed | Completed |
| PR 05 | `feature/phase-4-skills` | Phase 4 skills discovery, `/skill`, `use_skill`, example skills | 52/52 passed | 26/26 passed | Completed |
| PR 06 | `feature/phase-5a-subagents` | Phase 5A isolated `run_subagent` | 55/55 passed | 28/28 passed | Completed |
| PR 07 | `feature/phase-5b-agents-md` | Phase 5B root & nested `AGENTS.md` support | 56/56 passed | 31/31 passed | Completed |
| PR 08 | `feature/phase-5c-context-compaction` | Phase 5C context compaction & `/compact`, `/tokens` | 57/57 passed | 33/33 passed | Completed |
| PR 09 | `security/hardening` | Security hardening & adversarial + E2E test suites | 57/57 passed | 41/41 passed (1 live skipped) | Completed |
| PR 10 | `docs/final-documentation` | Full documentation suite, templates, release summary | 57/57 passed | 41/41 passed (1 live skipped) | Completed |
