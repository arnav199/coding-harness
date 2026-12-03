# Beginner's Technical & Interview Learning Guide (`docs/LEARNING_GUIDE.md`)

Welcome! This guide is written for a second-year Computer Science student (or anyone preparing for software engineering and AI-systems interviews) who wants to understand **every single file** in `harness/` deeply enough to whiteboard and explain it from memory.

---

## Big Picture: How Does an AI Coding Assistant Actually Work?

A Large Language Model (LLM) has no hands:
- It **cannot** open a file on your laptop.
- It **cannot** run `python -m unittest`.
- It **cannot** remember what you said 10 seconds ago.

An LLM is simply a stateless web API: you send it a JSON list of messages over HTTP, and it predicts the next message.

To turn a text predictor into a coding assistant like Claude Code, we wrap it inside a normal Python program called a **coding harness**:

```text
User Prompt ──► main.py ──► agent_loop() ──► LLMClient (HTTP POST) ──► Cloud/Local LLM
                                ▲                                            │
                                │       "Please call read_file('calc.py')"   │
                                │◄───────────────────────────────────────────┘
                                ▼
                         ToolRegistry.execute()
                                │
                  ┌─────────────┼─────────────┐
                  ▼             ▼             ▼
           WorkspacePaths  Permissions  Subprocess Runner
```

Let's walk through all 10 major modules in order.

---

## Module 1: Configuration (`harness/config/settings.py`)

### 1. What problem it solves
Programs need settings (API URL, secret API key, model name, timeouts) without hardcoding secrets inside source files that get pushed to GitHub.

### 2. Why it exists
Centralizes reading `.env` files and OS environment variables into one validated, immutable `Settings` object so no other file has to call `os.environ` or guess default timeouts.

### 3. How it works
- `load_dotenv()` reads `KEY=VALUE` lines from `<cwd>/.env` and `<repo_root>/.env`.
- **Crucial Precedence Rule:** It checks `if key not in target` before setting a variable. If your terminal or `tests/run.py` already set `LLM_BASE_URL`, `.env` **never overwrites it**.
- `Settings.from_env()` checks that `LLM_BASE_URL` starts with `http://` or `https://` and that `LLM_MODEL` is present, raising `ConfigError` if missing.

### 4. Important functions
- `load_dotenv(path, environ=None) -> Dict[str, str]`
- `Settings.from_env(workspace_root=None, auto_approve=False, ...) -> Settings`

### 5. Input and output
- **Input:** OS environment dictionary + optional `.env` text file.
- **Output:** Frozen `Settings` dataclass (`base_url`, `api_key`, `model`, `command_timeout`, `context_limit`, `max_steps`).

### 6. How it connects to other modules
Called once by `main.py` at startup; passed into `LLMClient`, `ContextManager`, and tool builders.

### 7. Practical example
```python
settings = Settings.from_env(auto_approve=False)
print(settings.base_url)        # "https://api.groq.com/openai/v1"
print(settings.command_timeout) # 30.0
```

### 8. Important interview questions
- **Q: Why must OS environment variables override `.env` instead of `.env` overriding the OS environment?**
  *A:* Automated test suites (`tests/run.py`), Docker containers, and CI/CD pipelines inject temporary settings (such as pointing `LLM_BASE_URL` at a local mock server) via environment variables. If `.env` overwrote them, tests would accidentally hit production APIs and spend real money.
- **Q: Why validate that `LLM_BASE_URL` starts with `http://` or `https://`?**
  *A:* Python's `urllib.request.urlopen()` also accepts `file:///etc/passwd`! Restricting schemes prevents Server-Side Request Forgery (SSRF) and local file read abuse.

---

## Module 2: LLM Wire Models & HTTP Client (`harness/llm/models.py` & `client.py`)

### 1. What problem it solves
Talks to external LLM servers over the network reliably, translating raw HTTP bytes and provider quirks into clean Python objects while handling rate limits and network failures gracefully.

### 2. Why it exists
Isolates HTTP networking and OpenAI Chat Completions JSON formatting behind an **adapter boundary**. If you ever add Anthropic's native Messages API or a gRPC client later, `agent_loop()` does not change.

### 3. How it works
1. Serializes `{"model": ..., "messages": ..., "tools": ...}` to UTF-8 JSON bytes.
2. Sends `POST <base_url>/chat/completions` with `Authorization: Bearer <key>` and `User-Agent: coding-harness/1.0`.
3. If the server returns `HTTP 429` (rate limit), sleeps `1.0s` then `2.0s` (`<= 3s` total) and retries before failing.
4. Parses `choices[0].message` into `LLMResponse` and logs `usage` token counts to `stderr`.

### 4. Important functions
- `LLMClient.chat(messages, tools=None, temperature=None) -> LLMResponse`
- `LLMResponse.to_assistant_message() -> Dict[str, Any]`
- `normalize_arguments(raw_arguments) -> str`

### 5. Input and output
- **Input:** `messages` list (`system`, `user`, `assistant`, `tool`) + `tools` JSON Schemas.
- **Output:** `LLMResponse` (or raises `LLMError` with `status_code`).

### 6. How it connects to other modules
Called by `agent_loop()` (for reasoning) and `ContextManager` (for summarizing old messages). Logs token usage through `HarnessLogger`.

### 7. Practical example
```python
resp = client.chat([{"role": "user", "content": "What is 2 + 2?"}])
print(resp.content)         # "4"
print(resp.has_tool_calls)  # False
```

### 8. Important interview questions
- **Q: Why must `tool_calls[].function.arguments` stay a JSON string when appended back into `messages`?**
  *A:* In the Chat Completions wire spec, `arguments` is typed as `string` (so models can stream partial JSON tokens). If you parse it into a Python `dict` and put that `dict` into `messages`, strict providers return `HTTP 400 Bad Request`.
- **Q: Why strip extra response fields (like `reasoning` or `refusal`) in `to_assistant_message()`?**
  *A:* Providers often add custom output-only fields to responses that their own input validators reject on the next turn. Keeping only `role`, `content`, and `tool_calls` guarantees cross-provider compatibility.

---

## Module 3: Workspace Path Security (`harness/security/paths.py`)

### 1. What problem it solves
Prevents a confused or prompt-injected model from reading `~/.ssh/id_rsa`, reading `.env` API keys, overwriting `.git/hooks/pre-commit`, or escaping the project folder with `../../`.

### 2. Why it exists
Centralizes **all** filesystem path validation in one audited class (`WorkspacePaths`) so individual tools don't implement ad-hoc string checks that miss symlinks or Windows edge cases.

### 3. How it works
1. Rejects empty paths, null bytes (`\x00`), NTFS Alternate Data Streams (`file.txt:$DATA`), and Windows DOS device names (`CON`, `NUL`, `COM1`).
2. Resolves canonical paths via `os.path.realpath()` (which expands `..` AND follows every symlink along the path).
3. Verifies `os.path.commonpath([workspace_root, real_target]) == workspace_root`.
4. Blocks `.git/` internals and secret filenames (`.env`, `.env.*`, `*.pem`, `*.key`, `id_rsa`) while allowing `.env.example`.

### 4. Important functions
- `WorkspacePaths.resolve_path(raw_path, for_write=False) -> str`
- `truncate_output(text, max_chars=10000) -> str`

### 5. Input and output
- **Input:** Raw path string proposed by the LLM (e.g. `"src/calc.py"` or `"../../etc/passwd"`).
- **Output:** Canonical absolute path string inside the workspace, or raises `SecurityError`.

### 6. How it connects to other modules
Used by `read_file`, `write_file`, `discover_skills`, and `AgentsInstructionLoader`.

### 7. Practical example
```python
paths = WorkspacePaths("/tmp/demo")
paths.resolve_path("sub/app.py")    # "/tmp/demo/sub/app.py"
paths.resolve_path("../secret.txt") # raises SecurityError!
```

### 8. Important interview questions
- **Q: Why isn't `if ".." in path` or `str.startswith(workspace_root)` secure enough?**
  *A:* Two reasons: (1) `startswith("/app/work")` falsely matches sibling folder `"/app/work_evil"`! `os.path.commonpath` compares path segments properly. (2) A symlink `inside_link -> /etc/passwd` contains zero `".."` characters! Only `os.path.realpath()` resolves symlinks to their real destination before checking containment.
- **Q: Why block `.git/` for both reads and writes?**
  *A:* Writing `.git/hooks/pre-commit` plants malicious scripts that execute next time the developer runs `git commit` (RCE). Reading `.git/config` can leak Personal Access Tokens embedded in HTTPS clone URLs.

---

## Module 4: Permissions & Controlled Execution (`harness/security/permissions.py` & `execution.py`)

### 1. What problem it solves
Gives the agent the power to edit files and run tests while keeping a human in control and stopping runaway commands from hanging forever or leaking secrets.

### 2. Why it exists
Separates **policy approval** (`PermissionManager`) and **OS process lifecycle management** (`execute_shell_command`) from tool schema definitions.

### 3. How it works
- `PermissionManager.approve()` prints `Allow <op>: <target> ? [y/N]` to `stderr`, reads one line from the shared `stdin` stream, and approves **only** on `y`/`yes` (or `--yes`). `EOF` defaults to **deny**.
- `execute_shell_command()` scrubs `LLM_API_KEY` from the child's environment, sets `stdin=DEVNULL`, attaches a **Windows NT Job Object** (Windows) or **new process session** (Linux/macOS), and kills the entire child process tree if `timeout_seconds` expires.

### 4. Important functions
- `PermissionManager.approve(operation, target_summary) -> bool`
- `execute_shell_command(command, cwd, timeout_seconds) -> CommandResult`

### 5. Input and output
- **Input:** Shell command string, workspace `cwd`, timeout in seconds.
- **Output:** `CommandResult(exit_code, stdout, stderr, timed_out)`.

### 6. How it connects to other modules
Called by `write_file` and `run_command`.

### 7. Practical example
When the model runs `python -c "import time; time.sleep(30)"` with `LLM_COMMAND_TIMEOUT=2`, `execute_shell_command` kills both the shell wrapper and the Python child after 2 seconds and returns `CommandResult(..., timed_out=True)`.

### 8. Important interview questions
- **Q: Why does simple `subprocess.run(..., shell=True, timeout=2)` hang on Windows when a child process sleeps?**
  *A:* `shell=True` spawns `cmd.exe`, which spawns `python.exe`. On timeout, `proc.kill()` only kills `cmd.exe`, leaving `python.exe` alive holding the inherited stdout/stderr pipe handles open until `sleep` finishes! Assigning `cmd.exe` to a Windows Job Object and calling `TerminateJobObject` (or `os.killpg` on Linux/macOS) terminates every descendant process immediately.
- **Q: When the user answers `n` to a permission prompt, why return `"Denied: ..."` to the LLM instead of crashing the program?**
  *A:* Returning `"Denied"` as a normal tool result lets the LLM adapt gracefully—for example, printing the suggested command or code snippet for the user to run manually!

---

## Module 5: Tool Registry & Built-In Tools (`harness/tools/`)

### 1. What problem it solves
Translates LLM function-call names and JSON strings into validated Python function calls without ever letting bad model inputs crash the harness.

### 2. Why it exists
Provides a uniform plugin pattern (`ToolDefinition` + `ToolRegistry`) for `read_file`, `write_file`, `run_command`, `use_skill`, and `run_subagent`.

### 3. How it works
- Stores `ToolDefinition` objects containing OpenAI JSON Schemas and handler functions.
- `execute(name, arguments_json)` parses JSON, checks required parameters and JSON types via `validate_tool_arguments()`, runs `handler(args)`, and catches all exceptions into `"Error: ..."` strings.
- `without("run_subagent")` returns a cloned registry omitting restricted tools for subagents.

### 4. Important functions
- `ToolRegistry.register(tool)`
- `ToolRegistry.schemas() -> List[Dict[str, Any]]`
- `ToolRegistry.without(*names) -> ToolRegistry`
- `ToolRegistry.execute(name, arguments_json) -> str`

### 5. Input and output
- **Input:** Tool `name` (`str`) and raw `arguments_json` (`str`).
- **Output:** Always a `str` (tool output, `"Denied: ..."`, or `"Error: ..."`).

### 6. How it connects to other modules
Invoked inside `agent_loop()` on every `ToolCall` returned by `LLMClient`.

### 7. Practical example
```python
result = registry.execute("read_file", '{"path": "missing.py"}')
# Returns: "Error: file not found: missing.py" (never raises!)
```

### 8. Important interview questions
- **Q: Why truncate tool outputs to ~10,000 characters?**
  *A:* Every tool result stays in `messages` and is re-sent on every subsequent turn. A single `run_command` printing 5 MB of logs (~1.25M tokens) would immediately blow past the model's context window and exhaust rate limits.

---

## Module 6: Iterative Agent Loop & System Prompts (`harness/agent/loop.py` & `prompts.py`)

### 1. What problem it solves
Allows the model to chain arbitrarily complex sequences of actions (read -> test -> edit -> re-test) autonomously until a task is solved.

### 2. Why it exists
This `while`/`for` loop is the defining heart of an AI agent—turning single-turn Q&A into multi-step problem solving.

### 3. How it works
1. `build_system_prompt()` tells the model its working directory, OS, tool guidelines, skill summaries, and `AGENTS.md` conventions.
2. `agent_loop()` loops up to `max_steps` (default `20`):
   - Calls `client.chat(messages, tools)`.
   - Appends the assistant message to `messages`.
   - If `not response.has_tool_calls`, returns `response.content` (task complete!).
   - Otherwise runs every tool call in `response.tool_calls`, appends matching `role: "tool"` messages (matched by `tool_call_id`), invokes `post_step_hook`, and repeats.

### 4. Important functions
- `agent_loop(messages, client, registry, logger=None, max_steps=20, post_step_hook=None) -> str`
- `build_system_prompt(...) -> str`

### 5. Input and output
- **Input:** Mutable `messages` conversation list + `LLMClient` + `ToolRegistry`.
- **Output:** Final assistant text response (`str`), with `messages` updated in place.

### 6. How it connects to other modules
Called by `main.py` for user prompts and by `run_subagent.py` for child subagent tasks.

### 7. Practical example
Fixing a bug takes 4 iterations of `agent_loop()`: (1) `read_file`, (2) `run_command` tests, (3) `write_file` fix, (4) `run_command` tests -> plain-text summary returned on iteration 5!

### 8. Important interview questions
- **Q: Who decides when `agent_loop()` stops?**
  *A:* Normally the LLM decides by replying with plain text (`tool_calls` empty). However, the harness enforces an upper bound (`max_steps = 20`) so a confused model stuck in a loop cannot run forever or drain API budgets.
- **Q: What happens if the model emits two `tool_calls` in a single response?**
  *A:* Both calls stay inside **one** `assistant` message, followed immediately by **two** separate `role: "tool"` messages whose `tool_call_id` fields match each call's `id`. Missing either tool message causes an API `400` error on the next request.

---

## Module 7: Skills System (`harness/skills/parser.py` & `loader.py`)

### 1. What problem it solves
Packages domain workflows (`explain-code`, `write-tests`, `project-stats`, `security-audit`) without bloating every single API request with thousands of tokens of unused instructions.

### 2. Why it exists
Implements **progressive disclosure**: advertise cheap 1-line summaries up front; load full instructions and helper script paths only when needed.

### 3. How it works
- Scans `skills/*/SKILL.md` inside the workspace (validating paths via `WorkspacePaths`).
- `parse_frontmatter()` splits the `---` YAML-like metadata header (`name`, `description`) from the Markdown body.
- When invoked by `/skill-name args` or `use_skill(name)`, `render_skill_instructions()` strips the header, prepends `Skill folder: skills/<name>`, and substitutes `$ARGUMENTS`.

### 4. Important functions
- `parse_frontmatter(raw_text) -> Tuple[Dict[str, str], str]`
- `discover_skills(paths, logger=None) -> Dict[str, Skill]`
- `Skill.render(arguments="") -> str`

### 5. Input and output
- **Input:** `skills/*/SKILL.md` files on disk + user/model arguments.
- **Output:** `Dict[str, Skill]` registry and rendered instruction strings.

### 6. How it connects to other modules
Summaries feed `build_system_prompt()`; full bodies are loaded by `main.py` (`/skill`) or `use_skill.py`.

### 7. Practical example
Asking `"How many lines of code are in this project?"` causes the model to call `use_skill({"name": "project-stats"})`, learn about `skills/project-stats/scripts/stats.py`, and run it via `run_command`.

### 8. Important interview questions
- **Q: What is the difference between a tool and a skill?**
  *A:* A **tool** is executable Python capability (`read_file`, `run_command`). A **skill** is reusable procedural knowledge (`SKILL.md` prompt instructions + optional scripts) that teaches the model *how* to combine its tools to perform a specialized workflow.

---

## Module 8: Subagents & `AGENTS.md` (`harness/tools/run_subagent.py` & `harness/instructions/agents_md.py`)

### 1. What problem it solves
- **Subagents:** Keeps noisy multi-file research out of the main conversation history.
- **`AGENTS.md`:** Automatically loads repository-specific coding and testing rules without manual copy-pasting.

### 2. Why it exists
Scales the coding harness from toy single-file scripts to multi-directory repositories.

### 3. How it works
- `run_subagent(task)` builds a fresh `[system, user(task)]` list, strips `run_subagent` via `parent_registry.without("run_subagent")`, runs `agent_loop()`, and returns **only** the final summary string—discarding intermediate child `read_file` outputs.
- `AgentsInstructionLoader` discovers root `AGENTS.md` and nested `<subdir>/AGENTS.md` files, frames them explicitly as untrusted repository conventions, and attaches nested rules once when reading files in that subdirectory.

### 4. Important functions
- `make_run_subagent_tool(...) -> ToolDefinition`
- `AgentsInstructionLoader.format_for_system_prompt() -> str`
- `AgentsInstructionLoader.applicable_for_path(resolved_path) -> List[AgentsInstructionFile]`

### 5. Input and output
- **Subagent:** `task: str` -> concise summary `str`.
- **`AGENTS.md`:** Workspace `AGENTS.md` files -> formatted system-prompt section `str`.

### 6. How it connects to other modules
Wired into `build_tool_registry()` and `build_system_prompt()` in `main.py`.

### 7. Practical example
Parent delegates `run_subagent({"task": "Find every file importing urllib"})`. Subagent reads 12 files (`~20,000` chars), replies with 3 lines (`~150` chars), saving ~99% of parent context tokens!

### 8. Important interview questions
- **Q: Why must `run_subagent` be removed from a subagent's own tool registry?**
  *A:* Without removing `run_subagent`, a confused subagent could spawn another subagent recursively without bound, multiplying API requests exponentially!
- **Q: How is `AGENTS.md` different from `SKILL.md`?**
  *A:* `AGENTS.md` defines *always-on* project-wide invariants (e.g., "use 4 spaces, run tests with unittest"). `SKILL.md` defines *task-specific* workflows loaded only on demand via progressive disclosure.

---

## Module 9: Context Compaction (`harness/agent/context.py`)

### 1. What problem it solves
Prevents long chat sessions from crashing when conversation history grows larger than `LLM_CONTEXT_LIMIT`.

### 2. Why it exists
Because the Chat Completions API is stateless, every turn resends the entire conversation (`O(N^2)` cumulative token cost across `N` turns unless compacted).

### 3. How it works
1. Estimates tokens via `len(json.dumps(messages)) // 4`.
2. When above `context_limit`, keeps `messages[0]` (`system`) and partitions remaining messages with `group_into_turns()` exclusively right before `role == "user"` messages.
3. Summarizes older turn groups via a tool-free `client.chat(..., tools=None)` call (falling back to deterministic `build_fallback_summary()` if the API errors).
4. Rebuilds `messages` in place: `[system, summary_user, summary_ack, ...recent_turns, newest_user_message]`.

### 4. Important functions
- `estimate_messages_tokens(messages) -> int`
- `group_into_turns(messages) -> List[List[Dict[str, Any]]]`
- `ContextManager.maybe_compact(messages, force=False) -> Tuple[bool, int, int]`

### 5. Input and output
- **Input:** Mutable `messages` list.
- **Output:** `(did_compact, tokens_before, tokens_after)`, mutating `messages` safely in place.

### 6. How it connects to other modules
Called by `main.py` before each turn, on `/compact`, and after tool steps via `mid_loop_compaction_hook`.

### 7. Practical example
In an 8-turn session with `LLM_CONTEXT_LIMIT=1500`, turns 1–5 are condensed into a 100-token summary while turn 7 and turn 8 stay verbatim.

### 8. Important interview questions
- **Q: What goes wrong if you naively drop `messages[1:10]` to shorten history?**
  *A:* If message 10 happens to be a `role: "tool"` message whose matching `assistant` `tool_calls` message was at index 9, the next API call fails immediately with `HTTP 400: tool message has no preceding tool_calls`. Cutting only at `user` turn boundaries guarantees `tool_calls` and `tool` results always stay paired.

---

## Module 10: CLI Entry Point, Errors & Logging (`harness/main.py` & `harness/utils/`)

### 1. What problem it solves
Connects human terminal input (`stdin`, CLI flags, slash commands) to the agent subsystem while keeping `stdout` clean and ensuring no unhandled stack trace ever reaches the user.

### 2. Why it exists
Provides a clean top-level shell interface (`-p` one-shot mode and interactive REPL) plus structured `stderr` telemetry (`HarnessLogger`) and secret scrubbing (`redact_secrets`).

### 3. How it works
- Parses `-p` and `--yes` in any order.
- Routes both `-p "<line>"` and REPL lines through the exact same `handle_input_line()` function.
- Catches `ConfigError`, `LLMError`, `HarnessError`, and `KeyboardInterrupt` at the top boundary, printing clear messages to `stderr` and returning semantic POSIX exit codes (`0`, `1`, `2`, `130`).

### 4. Important functions
- `main(argv=None) -> int`
- `handle_input_line(...) -> str`
- `redact_secrets(text, secrets=()) -> str`

### 5. Input and output
- **Input:** `sys.argv`, `sys.stdin`, `.env` / environment variables.
- **Output:** Assistant replies on `stdout`, traces/tokens/errors on `stderr`, process exit code.

### 6. How it connects to other modules
Wires every module (`Settings`, `WorkspacePaths`, `PermissionManager`, `LLMClient`, `ToolRegistry`, `ContextManager`, `agent_loop`) together via dependency injection.

### 7. Practical example
Piping `printf "hello\n/tokens\n/exit\n" | python harness/main.py` executes one chat turn, prints token stats, and exits cleanly with code `0`.

### 8. Important interview questions
- **Q: Why write token counts and tool traces to `stderr` instead of `stdout`?**
  *A:* Unix composability: if a developer pipes `python harness/main.py -p "Write JSON config" > config.json`, `config.json` receives only the model's answer from `stdout`, uncorrupted by `[tokens: ...]` logs on `stderr`.
