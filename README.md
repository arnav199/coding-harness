# AI Coding Harness

A modular, security-conscious, zero-dependency terminal AI coding assistant written in Python, inspired by Claude Code.

**AI Coding Harness** connects any OpenAI-compatible Chat Completions LLM provider (Groq, Google Gemini, OpenRouter, Ollama, OpenAI) to a local developer workspace through a clean **agent loop**, validated **JSON Schema tools**, **human-in-the-loop permission prompts**, **progressive-disclosure skills (`SKILL.md`)**, **isolated subagents**, **`AGENTS.md` project instructions**, and **turn-safe context compaction**—implemented from scratch using only the Python standard library.

---

## What the Coding Harness Does

An LLM by itself can only read text and predict text—it cannot inspect files, edit source code, or run unit tests. The **harness** is the deterministic runtime around the model:

1. Sends conversation history, environment context, and JSON Schema tool definitions to the configured LLM API.
2. Parses structured `tool_calls` requested by the model while keeping decision-making strictly separated from execution.
3. Validates every requested path, argument schema, and user permission boundary in Python before performing any side effect.
4. Feeds tool outputs (`read_file`, `write_file`, `run_command`, `use_skill`, `run_subagent`) back into the iterative agent loop until the task is complete.

For example, inside a project directory you can ask:

```text
> Run the unit tests, diagnose every failure, fix the bugs, re-run the tests to verify they pass, and explain what changed.
```

---

## Feature Overview

- **Provider-Agnostic LLM Client (`harness/llm/`):** Speaks the OpenAI-compatible `POST /chat/completions` protocol with bounded HTTP 429 rate-limit retries, friendly HTTP/network error reporting, malformed JSON defenses, and `stderr` token usage telemetry.
- **Iterative Agent Loop & REPL (`harness/agent/`):** Supports multi-step sequential tool chains, parallel tool calls in a single turn, `MAX_STEPS` runaway loop protection, persistent multi-turn chat sessions, one-shot `-p` execution, and local slash commands (`/help`, `/clear`, `/compact`, `/tokens`, `/exit`).
- **Workspace-Confined File & Shell Tools (`harness/tools/`):**
  - `read_file(path)` — UTF-8 text inspection with binary detection, secret blocking, and 10,000-character truncation.
  - `write_file(path, content)` — Permission-gated file creation and updates with automatic parent directory creation.
  - `run_command(command)` — Permission-gated shell execution with `stdout`/`stderr`/exit-code capture, `LLM_COMMAND_TIMEOUT` enforcement, and OS process-tree termination.
- **Progressive-Disclosure Skills (`harness/skills/`):** Discovers `skills/*/SKILL.md` modules, advertises concise `name: description` summaries in the system prompt, and loads full Markdown instructions + bundled scripts/references only when invoked via `/skill-name [args]` or `use_skill(name)`.
- **Isolated Subagents (`run_subagent`):** Delegates exploratory research to a fresh-context child `agent_loop` without `run_subagent` (preventing recursive spawning) while preserving parent workspace and permission boundaries.
- **Repository Instructions (`AGENTS.md`):** Discovers root and nested `<subdir>/AGENTS.md` conventions with scope precedence and untrusted-data framing.
- **Turn-Safe Context Compaction (`ContextManager`):** Monitors estimated token usage against `LLM_CONTEXT_LIMIT` and summarizes older turns without ever separating `assistant` `tool_calls` from their answering `role: "tool"` messages, with deterministic fallback on API failure.
- **Defense-in-Depth Security (`harness/security/`):** Canonical `realpath` confinement, symlink escape prevention, NTFS Alternate Data Stream & reserved DOS device blocking, `.env` / `.git` / private-key protection, `LLM_API_KEY` child-environment scrubbing, and `Bearer` log redaction.

---

## Architecture Overview

```mermaid
flowchart LR
    USER["Terminal User<br/>(REPL or -p prompt)"] --> MAIN["CLI & Slash Router<br/>(harness/main.py)"]
    MAIN --> LOOP["Agent Loop<br/>(harness/agent/loop.py)"]
    MAIN --> CTX["Context Compactor<br/>(harness/agent/context.py)"]
    LOOP <--> CLIENT["LLM HTTP Client<br/>(harness/llm/client.py)"]
    CLIENT <--> API["OpenAI-Compatible<br/>Chat Completions API"]
    LOOP --> REG["Tool Registry<br/>(harness/tools/registry.py)"]
    REG --> PATHS["Workspace Path Guard<br/>(harness/security/paths.py)"]
    REG --> PERMS["Permission Gate [y/N]<br/>(harness/security/permissions.py)"]
    REG --> EXEC["Process-Tree Runner<br/>(harness/security/execution.py)"]
    REG --> SKILLS["Skills Loader<br/>(harness/skills/)"]
    REG --> SUB["Isolated Subagent<br/>(run_subagent)"]
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for detailed sequence diagrams and module interactions.

---

## Technology Stack & Prerequisites

- **Language:** Python 3.8+ (tested up to Python 3.13)
- **Runtime Dependencies:** **None** — 100% Python Standard Library (`urllib.request`, `json`, `subprocess`, `dataclasses`, `typing`, `ctypes`, `unittest`)
- **Supported OS:** Linux, macOS, and Windows (PowerShell / Command Prompt)
- **LLM Provider:** Any free or paid OpenAI-compatible endpoint (Groq, Google Gemini, OpenRouter, local Ollama)

---

## Installation & Configuration

```bash
# 1. Clone the repository
git clone https://github.com/arnav199/coding-harness.git
cd coding-harness

# 2. (Optional) Create an isolated virtual environment
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1

# 3. Configure your LLM provider credentials
cp .env.example .env      # Windows CMD: copy .env.example .env
```

Edit `.env` and fill in one provider block (never commit `.env`):

```ini
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=gsk_your_api_key_here
LLM_MODEL=openai/gpt-oss-120b
```

Existing OS environment variables always take precedence over `.env`. Full provider instructions (Groq, Gemini, OpenRouter, Ollama) are in [docs/SETUP.md](docs/SETUP.md).

---

## Running the Application

### 1. One-Shot Mode (`-p`)

```bash
python harness/main.py -p "Summarize the architecture of this repository."
```

### 2. Interactive Chat Mode (REPL)

```bash
python harness/main.py
```

Inside the REPL:
- `/help` — List built-in slash commands and discovered workspace skills
- `/tokens` — View estimated context window usage and cumulative session API tokens
- `/compact` — Compact older turns into a summary immediately
- `/clear` — Reset conversation history back to the system prompt
- `/<skill-name> [args]` — Invoke a workspace skill directly (e.g., `/explain-code harness/agent/loop.py`)
- `/exit` (or `Ctrl+D` / `Ctrl+Z`) — Exit cleanly

### 3. Automated Approval Flag (`--yes`)

By default, `write_file` and `run_command` pause and ask `[y/N]` on the terminal. In disposable practice folders or automated tests, pass `--yes`:

```bash
python harness/main.py --yes -p "Run unit tests and report any failures."
```

### Example Prompts to Try (in a separate sandbox folder)

```bash
cp -r examples/playground ../playground-demo
cp -r skills ../playground-demo/skills
cd ../playground-demo
python ../coding-harness/harness/main.py
```

- `> /project-stats`
- `> /explain-code calc.py`
- `> Run the unit tests, find all bugs in calc.py and utils.py, fix them, and re-run the tests.`
- `> /write-tests calc.py`

---

## Running Tests

All offline tests use a local deterministic mock Chat Completions server (`tests/mock_server.py`) — **no internet connection or API key is required**:

```bash
# Run required contract phases (Phases 0–4: 52 black-box tests)
python tests/run.py all

# Run Phase 5 stretch-goal contract tests (subagents, AGENTS.md, compaction: 5 tests)
python tests/run.py 5

# Run a single phase with verbose diagnostics or keyword filter
python tests/run.py 3 -v -k timeout

# Run all 42 unit, security, and end-to-end integration tests
python -m unittest discover -s tests -p "test_*.py" -v

# (Optional) Run live provider smoke test when real credentials are configured in .env
HARNESS_LIVE_TEST=1 python -m unittest -v tests/integration/test_live_provider.py
```

---

## Project Structure

```text
coding-harness/
├── harness/                     # Modular Python coding harness implementation
│   ├── main.py                  # CLI entry point, slash router, and REPL loop
│   ├── config/settings.py       # .env loader (OS-env precedence) & Settings dataclass
│   ├── llm/                     # Chat Completions HTTP client, retries & wire models
│   ├── agent/                   # Iterative agent_loop, system prompts & compaction
│   ├── tools/                   # ToolRegistry + read_file, write_file, run_command, use_skill, run_subagent
│   ├── security/                # WorkspacePaths, PermissionManager & process-tree runner
│   ├── skills/                  # SKILL.md frontmatter parser & progressive loader
│   ├── instructions/            # Root & nested AGENTS.md loader with trust boundaries
│   └── utils/                   # Custom exception hierarchy, stderr logger & redaction
├── skills/                      # Bundled workspace skills (explain-code, write-tests, project-stats, security-audit)
├── starter/                     # Original untouched Python & JavaScript Phase 0 starters
├── examples/                    # Playground buggy project & sample workshop skills
├── tests/                       # Contract runner + unit, security & E2E integration suites
├── docs/                        # Architecture, Setup, Security, API, Learning Guide, PR records & Phase 0–5 guides
├── AGENTS.md                    # Repository-specific coding guidelines
├── CHANGELOG.md                 # Release history
└── CONTRIBUTING.md              # Branching, commit, testing & PR standards
```

---

## Documentation Index

| Document | Purpose |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, Mermaid diagrams, message lifecycle, tool dispatch, subagents & compaction |
| [docs/SETUP.md](docs/SETUP.md) | Python setup, virtual environments, free API keys (Groq, Gemini, OpenRouter, Ollama) |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Stacked PR workflow, testing strategy, Conventional Commits & debugging |
| [docs/SECURITY.md](docs/SECURITY.md) | Workspace confinement, permissions, process-tree kills, secret scrubbing & honest limitations |
| [docs/API_REFERENCE.md](docs/API_REFERENCE.md) | Public classes/functions, JSON tool schemas, environment variables & CLI flags |
| [docs/LEARNING_GUIDE.md](docs/LEARNING_GUIDE.md) | Beginner-friendly module-by-module CS walkthrough + technical interview Q&A |
| [docs/PULL_REQUESTS.md](docs/PULL_REQUESTS.md) | Complete stacked PR index (`PR 00` – `PR 10`) and review summaries in `docs/prs/` |
| [docs/phase-0.md](docs/phase-0.md) – [docs/phase-5.md](docs/phase-5.md) | Original step-by-step educational phase guides, [Contract](docs/contract.md), [Primer](docs/primer.md), [Glossary](docs/glossary.md) |

---

## Security Considerations & Known Limitations

- **Shell Execution Is Not an OS Sandbox:** `run_command` enforces explicit `[y/N]` user approval (unless `--yes` is passed), scopes `cwd` to the workspace, scrubs `LLM_API_KEY` from child environments, caps output size, and kills child process trees on timeout, **but** an approved command still executes with your OS user permissions. Never pass `--yes` on untrusted repositories outside a disposable container or VM.
- **Provider Tool-Calling Differences:** Tool-calling reliability depends on the chosen model. Cloud tool-use models (Groq, Gemini 2.5 Flash, OpenRouter tool models) follow complex multi-step loops much more reliably than small quantized local models.
- **Approximate Token Counting:** Context compaction estimates tokens as `len(json.dumps(messages)) // 4` to stay dependency-free rather than bundling provider-specific tokenizers.
- **Whole-File Writes:** `write_file` writes complete file contents rather than line-diff patches; on multi-thousand-line files, models consume more output tokens than diff-based editors.

See [docs/SECURITY.md](docs/SECURITY.md) and [CONTRIBUTING.md](CONTRIBUTING.md) before extending tools or running in automated environments.
