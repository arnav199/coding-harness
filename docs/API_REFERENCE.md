# API & CLI Reference (`docs/API_REFERENCE.md`)

## 1. Command-Line Interface (`harness/main.py`)

```text
usage: python harness/main.py [-h] [-p PROMPT] [--yes]
```

| Argument / Flag | Type | Default | Description |
|---|---|---|---|
| `-p`, `--prompt <TEXT>` | `str` | `None` | Run `<TEXT>` (prompt or slash command) in one-shot mode, print output to `stdout`, and exit |
| `--yes`, `-y` | flag | `False` | Auto-approve `write_file` and `run_command` operations without interactive `[y/N]` prompts |
| `-h`, `--help` | flag | — | Print CLI usage help and exit `0` |

### Exit Codes

| Exit Code | Meaning |
|---|---|
| `0` | Successful completion (one-shot answer, `/exit`, or clean `EOF` in REPL) |
| `1` | Configuration error (`ConfigError`), upstream API/network failure (`LLMError`), or runtime `HarnessError` |
| `2` | Invalid command-line flags (`_CLIUsageError`) |
| `130` | Interrupted by user (`Ctrl+C` / `KeyboardInterrupt`) |

### Interactive & One-Shot Slash Commands

| Command | Calls LLM? | Behavior |
|---|---|---|
| `/help` | No | Lists built-in slash commands and all discovered workspace skills |
| `/clear` | No | Resets `messages` in place to `[messages[0]]` (preserving the system prompt) |
| `/tokens` | No | Displays estimated context window usage (`~tokens / limit`) and cumulative session API usage |
| `/compact` | Yes (summary) | Forces immediate turn-safe compaction of completed turns (with local fallback on API error) |
| `/exit` | No | Exits the harness cleanly with exit code `0` |
| `/<skill> [args]` | Yes | Renders `skills/<skill>/SKILL.md` with `$ARGUMENTS` replaced by `[args]` and runs `agent_loop()` |
| `/<unknown>` | No | Prints `Unknown command: /<unknown>` |

---

## 2. Environment Variables (`harness/config/settings.py`)

Existing OS environment variables always take precedence over `.env` files (`<cwd>/.env` checked first, `<repo_root>/.env` second).

| Variable | Required | Default | Description |
|---|---|---|---|
| `LLM_BASE_URL` | **Yes** | — | Base API URL (`http://` or `https://`), e.g. `https://api.groq.com/openai/v1` |
| `LLM_MODEL` | **Yes** | — | Provider model identifier, e.g. `openai/gpt-oss-120b` or `gemini-2.5-flash` |
| `LLM_API_KEY` | Provider-dependent | `""` | Bearer token sent in `Authorization: Bearer <LLM_API_KEY>` |
| `LLM_COMMAND_TIMEOUT` | No | `30` | Maximum wall-clock seconds before `run_command` kills a child process tree |
| `LLM_CONTEXT_LIMIT` | No | `100000` | Approximate token threshold at which `ContextManager` triggers compaction |
| `LLM_HTTP_TIMEOUT` | No | `120` | Socket timeout in seconds for each `POST /chat/completions` request |
| `LLM_MAX_STEPS` | No | `20` | Maximum tool-calling iterations per user prompt inside `agent_loop()` |

---

## 3. Built-In Tool JSON Schemas (`harness/tools/`)

Every tool is advertised in the `tools` array of `POST /chat/completions` using `{ "type": "function", "function": { ... } }`.

### 3.1 `read_file`
- **Permission required:** No
- **Schema:**
  ```json
  {
    "name": "read_file",
    "description": "Read a UTF-8 text file inside the project workspace and return its contents.",
    "parameters": {
      "type": "object",
      "properties": {
        "path": {
          "type": "string",
          "description": "Path to the file, relative to the project working directory."
        }
      },
      "required": ["path"]
    }
  }
  ```
- **Returns:** File contents (truncated at `10,000` chars) or `"Error: ..."`.

### 3.2 `write_file`
- **Permission required:** Yes (`[y/N]` or `--yes`)
- **Schema:**
  ```json
  {
    "name": "write_file",
    "description": "Create a new text file or overwrite an existing text file inside the project workspace, creating parent folders if needed.",
    "parameters": {
      "type": "object",
      "properties": {
        "path": {
          "type": "string",
          "description": "Path to the file, relative to the project working directory."
        },
        "content": {
          "type": "string",
          "description": "Complete text content to write into the file."
        }
      },
      "required": ["path", "content"]
    }
  }
  ```
- **Returns:** `"Wrote <N> characters to <rel_path>."`, `"Denied: ..."`, or `"Error: ..."`.

### 3.3 `run_command`
- **Permission required:** Yes (`[y/N]` or `--yes`)
- **Schema:**
  ```json
  {
    "name": "run_command",
    "description": "Run a shell command inside the project working directory and return its exit code, stdout, and stderr.",
    "parameters": {
      "type": "object",
      "properties": {
        "command": {
          "type": "string",
          "description": "Shell command to execute in the project working directory."
        }
      },
      "required": ["command"]
    }
  }
  ```
- **Returns:** `"exit code: <N>\n<stdout>\n<stderr>"` (truncated at `10,000` chars), `"Error: command timed out after <T> seconds."`, or `"Denied: ..."`.

### 3.4 `use_skill`
- **Permission required:** No
- **Schema:**
  ```json
  {
    "name": "use_skill",
    "description": "Load the full instructions and folder path for a named skill listed in the system prompt.",
    "parameters": {
      "type": "object",
      "properties": {
        "name": {
          "type": "string",
          "description": "Name of the skill to load (for example 'project-stats')."
        },
        "arguments": {
          "type": "string",
          "description": "Optional arguments to substitute into $ARGUMENTS."
        }
      },
      "required": ["name"]
    }
  }
  ```
- **Returns:** `"Skill folder: skills/<folder>\n...\n\n<SKILL.md body>"` or `"Error: unknown skill ..."`.

### 3.5 `run_subagent`
- **Permission required:** No (child tool calls inherit parent `PermissionManager`)
- **Schema:**
  ```json
  {
    "name": "run_subagent",
    "description": "Delegate a self-contained research or multi-file inspection task to an isolated subagent with its own fresh conversation history, returning only its concise final answer.",
    "parameters": {
      "type": "object",
      "properties": {
        "task": {
          "type": "string",
          "description": "Complete, self-contained description of what the subagent should investigate or accomplish."
        }
      },
      "required": ["task"]
    }
  }
  ```
- **Returns:** Concise final text answer produced by the isolated child `agent_loop` (with `run_subagent` excluded from child tools).

---

## 4. Python Module API Summary

### `harness.config.settings`
- `load_dotenv(path: str, environ: Optional[MutableMapping[str, str]] = None) -> Dict[str, str]`
- `Settings.from_env(workspace_root=None, auto_approve=False, environ=None, load_env_files=True) -> Settings`

### `harness.llm`
- `TokenUsage(prompt_tokens: int, completion_tokens: int, total_tokens: int)`
- `ToolCall(id: str, name: str, arguments: str, type: str = "function")`
- `LLMResponse(role, content, tool_calls, finish_reason, usage, model)`
  - `.has_tool_calls -> bool`
  - `.to_assistant_message() -> Dict[str, Any]`
- `LLMClient(settings: Settings, logger: Optional[HarnessLogger] = None)`
  - `.chat(messages, tools=None, temperature=None) -> LLMResponse`

### `harness.agent`
- `build_system_prompt(workspace_root, tool_names=(), skills=None, agents_md_section="", is_subagent=False) -> str`
- `agent_loop(messages, client, registry, logger=None, max_steps=20, post_step_hook=None) -> str`
- `ContextManager(context_limit: int, client: LLMClient, logger: Optional[HarnessLogger] = None)`
  - `.estimate_tokens(messages) -> int`
  - `.maybe_compact(messages, force=False) -> Tuple[bool, int, int]`
  - `.mid_loop_compaction_hook(messages) -> None`

### `harness.security`
- `WorkspacePaths(workspace_root: str, allow_secrets: bool = False)`
  - `.resolve_path(raw_path: str, for_write: bool = False) -> str`
  - `.relpath(resolved_path: str) -> str`
- `PermissionManager(auto_approve=False, line_reader=None, prompt_stream=None)`
  - `.approve(operation: str, target_summary: str) -> bool`
- `execute_shell_command(command: str, cwd: str, timeout_seconds: float, extra_env=None) -> CommandResult`

### `harness.tools.registry`
- `ToolDefinition(name, description, parameters, handler, requires_permission=False)`
- `ToolRegistry`: `.register(tool)`, `.schemas(exclude=())`, `.without(*names)`, `.execute(name, arguments_json) -> str`

### `harness.skills` & `harness.instructions`
- `parse_frontmatter(raw_text: str) -> Tuple[Dict[str, str], str]`
- `discover_skills(paths: WorkspacePaths, logger=None) -> Dict[str, Skill]`
- `AgentsInstructionLoader(paths: WorkspacePaths, logger=None)`

### `harness.utils`
- Exceptions: `HarnessError`, `ConfigError`, `LLMError(message, status_code=None, retryable=False)`, `SecurityError`, `ToolError`
- `redact_secrets(text: str, secrets: Sequence[str] = ()) -> str`
- `HarnessLogger`: `.info()`, `.warn()`, `.error()`, `.tool_call()`, `.token_usage()`
