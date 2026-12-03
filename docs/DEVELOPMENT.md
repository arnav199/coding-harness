# Development Guide (`docs/DEVELOPMENT.md`)

## 1. Codebase Organization

```text
harness/
├── main.py                  # CLI flags (-p, --yes), slash commands, REPL loop
├── config/
│   └── settings.py          # load_dotenv() with OS-env precedence & Settings dataclass
├── llm/
│   ├── models.py            # TokenUsage, ToolCall, LLMResponse, wire normalizers
│   └── client.py            # LLMClient HTTP transport, 429 retry, JSON error handling
├── agent/
│   ├── prompts.py           # System prompt builder (OS, workspace, tools, skills, AGENTS.md)
│   ├── loop.py              # Iterative agent_loop() with step limit & post_step_hook
│   └── context.py           # Token estimation & turn-safe ContextManager compaction
├── tools/
│   ├── registry.py          # ToolDefinition, JSON Schema export, validation & dispatch
│   ├── read_file.py         # Workspace-scoped text file reader
│   ├── write_file.py        # Permission-gated file creator/updater
│   ├── run_command.py       # Permission-gated shell command tool
│   ├── use_skill.py         # On-demand skill loader tool
│   └── run_subagent.py      # Isolated fresh-context subagent delegation tool
├── security/
│   ├── paths.py             # Realpath confinement, symlink, ADS, DOS-device & secret guards
│   ├── permissions.py       # Shared stdin [y/N] approval gate
│   └── execution.py         # Subprocess runner with Windows JobObject / POSIX killpg cleanup
├── skills/
│   ├── parser.py            # SKILL.md frontmatter parser & $ARGUMENTS renderer
│   └── loader.py            # Workspace skill & supporting-resource discovery
├── instructions/
│   └── agents_md.py         # Root & nested AGENTS.md loader with scope precedence
└── utils/
    ├── errors.py            # HarnessError, ConfigError, LLMError, SecurityError, ToolError
    └── logging.py           # Stderr logger, session token accumulator & secret redaction
```

Protected baseline directories (never modify unnecessarily):
- `starter/python/main.py` and `starter/javascript/index.js`
- `tests/run.py`, `tests/cases.py`, `tests/mock_server.py`, `tests/framework.py`
- `examples/playground/`

---

## 2. Development & Stacked PR Workflow

1. **Inspect `git status` first:** Never overwrite uncommitted changes or commit directly to `main`.
2. **Branch naming conventions:**
   - `feature/<topic>` — New capabilities (e.g., `feature/phase-2-agent-loop`)
   - `security/<topic>` — Security hardening & adversarial suites
   - `fix/<topic>` — Bug fixes
   - `docs/<topic>` — Documentation improvements
3. **Conventional Commits:**
   - `feat(llm): implement configurable Chat Completions client`
   - `feat(security): add write_file, run_command, and permission prompts`
   - `test(security): harden filesystem guards and add security and E2E suites`
   - `docs(architecture): document agent loop and subagent isolation`
4. **Pull Request requirements:**
   Every PR follows `.github/PULL_REQUEST_TEMPLATE.md` (problem statement, objectives, implementation details, files modified, architectural decisions, test results, security analysis, limitations, and manual verification steps).

---

## 3. Running Tests

### Black-Box Contract Suite (`tests/run.py`)
Starts `tests/mock_server.py` per test case, runs `harness/main.py` inside a fresh temporary folder, and inspects HTTP JSON requests, filesystem side effects, exit codes, and output:

```bash
python tests/run.py 0          # Phase 0 (8 tests)
python tests/run.py 1          # Phase 1 (5 tests)
python tests/run.py 2          # Phase 2 (12 tests)
python tests/run.py 3          # Phase 3 (14 tests)
python tests/run.py 4          # Phase 4 (13 tests)
python tests/run.py all        # Phases 0–4 (52 tests)
python tests/run.py 5          # Phase 5 stretch goals (5 tests)
python tests/run.py 3 -v -k timeout   # Verbose dump + keyword filter
```

### Unit, Security & Integration Suites (`unittest`)

```bash
# Run all 42 unit, security, and integration tests
python -m unittest discover -s tests -p "test_*.py" -v

# Run individual suites
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/security -v
python -m unittest discover -s tests/integration -v

# Opt-in live provider integration test (requires .env API key)
HARNESS_LIVE_TEST=1 python -m unittest -v tests/integration/test_live_provider.py
```

---

## 4. Debugging Tips

- **Inspect `stderr` traces:** `HarnessLogger` writes `-> tool_name({...})` and `[tokens: X in, Y out, Z total]` to `stderr` while keeping `stdout` clean for final answers.
- **Verbose contract failure dumps:** Add `-v` (`python tests/run.py 2 -v`) to inspect exact `stdout`, `stderr`, exit code, and recorded JSON payloads sent to `MockLLM`.
- **Interactive mock server:** Run `python tests/mock_server.py` in one terminal and point `LLM_BASE_URL` at it in another terminal to debug REPL flows without spending API quota.

---

## 5. Code Quality Standards

- **Python 3.8+ Compatibility:** Use `from typing import Dict, List, Optional, Sequence, Tuple` rather than Python 3.10-only `str | None` runtime union syntax.
- **Zero Unnecessary Dependencies:** Stick to Python's standard library unless an external dependency solves a genuine problem standard library tools cannot.
- **No Unhandled Tracebacks:** Expected operational failures raise subclasses of `HarnessError`; tool failures inside `ToolRegistry.execute()` always return `"Error: ..."` or `"Denied: ..."` strings.
- **Security by Construction:** Every new file-touching tool or loader must accept `WorkspacePaths` and resolve paths via `paths.resolve_path(...)`; every state-mutating tool must gate on `PermissionManager.approve(...)`.
