# System Architecture (`docs/ARCHITECTURE.md`)

## 1. Architectural Philosophy

**AI Coding Harness** is structured around one foundational principle:

> **Separate LLM reasoning from host execution.**
> The LLM never touches files, processes, or credentials directly. It receives structured context and emits declarative proposals (`tool_calls`). Deterministic Python modules validate schemas, canonicalize paths, enforce user permissions, execute bounded operations, and return sanitized string results.

Every package under `harness/` owns a single responsibility and communicates through explicit, typed data structures with zero global mutable state.

---

## 2. High-Level Component Diagram

```mermaid
flowchart TB
    subgraph CLI["Presentation & Session Layer"]
        MAIN["harness/main.py<br/>CLI Parser, Slash Router, REPL"]
        LOG["harness/utils/logging.py<br/>Stderr Traces, Token Counter, Redactor"]
    end

    subgraph AGENT["Agent Orchestration Layer"]
        PROMPT["harness/agent/prompts.py<br/>System Prompt Builder"]
        LOOP["harness/agent/loop.py<br/>Iterative agent_loop()"]
        CTX["harness/agent/context.py<br/>Token Estimator & Turn Compactor"]
    end

    subgraph CONTEXT_SOURCES["Progressive & Repository Context"]
        SKILLS["harness/skills/<br/>parser.py + loader.py"]
        AGENTS_MD["harness/instructions/agents_md.py<br/>Root & Nested AGENTS.md"]
    end

    subgraph TOOLS["Tool Dispatch Layer"]
        REG["harness/tools/registry.py<br/>JSON Schema Validation & Dispatch"]
        RF["read_file.py"]
        WF["write_file.py"]
        RC["run_command.py"]
        US["use_skill.py"]
        RS["run_subagent.py"]
    end

    subgraph SEC["Security Enforcement Layer"]
        CFG["harness/config/settings.py<br/>.env + OS Env Validation"]
        PATHS["harness/security/paths.py<br/>Realpath Confinement & Secret Guard"]
        PERM["harness/security/permissions.py<br/>[y/N] Approval Gate"]
        EXEC["harness/security/execution.py<br/>JobObject / Process-Group Runner"]
    end

    subgraph LLM["Provider Adapter Layer"]
        CLIENT["harness/llm/client.py<br/>HTTP POST, 429 Retry, Error Mapping"]
        MODELS["harness/llm/models.py<br/>LLMResponse, ToolCall, TokenUsage"]
    end

    MAIN --> CFG
    MAIN --> PROMPT
    MAIN --> CTX
    MAIN --> LOOP
    PROMPT --> SKILLS
    PROMPT --> AGENTS_MD
    LOOP --> CLIENT
    CLIENT --> MODELS
    LOOP --> REG
    CTX --> CLIENT
    REG --> RF & WF & RC & US & RS
    RF & WF --> PATHS
    WF & RC --> PERM
    RC --> EXEC
    US --> SKILLS
    RS --> LOOP
    CLIENT --> LOG
    LOOP --> LOG
```

---

## 3. LLM Communication & Adapter Boundary (`harness/llm/`)

`LLMClient` encapsulates all HTTP transport concerns behind a single method:

```python
response: LLMResponse = client.chat(messages=messages, tools=tool_schemas)
```

1. **Request Construction:** Sends `POST <LLM_BASE_URL>/chat/completions` with `Content-Type: application/json`, `Authorization: Bearer <LLM_API_KEY>`, and `User-Agent: coding-harness/1.0` (avoiding Cloudflare error 1010 blocks on providers that reject Python's default `Python-urllib` header).
2. **Bounded Rate-Limit Retry:** On `HTTP 429`, retries up to 2 times (`1.0s`, `2.0s` — `<= 3.0s` total wait, honoring `Retry-After` when `<= 2.0s`) before raising `LLMError`.
3. **Wire Normalization:** Parses `choices[0].message` into `LLMResponse(role, content, tool_calls, finish_reason, usage)`.
   - Keeps `ToolCall.arguments` strictly as a JSON **string** (normalizing pre-parsed dicts from non-standard local engines back to JSON strings).
   - `LLMResponse.to_assistant_message()` strips provider-specific fields (`reasoning`, `refusal`, `annotations`) so re-sending conversation history never triggers `HTTP 400` validation errors.

---

## 4. End-to-End Message & Agent Loop Lifecycle

```mermaid
sequenceDiagram
    actor User
    participant CLI as main.py
    participant Ctx as ContextManager
    participant Loop as agent_loop()
    participant LLM as LLMClient
    participant Reg as ToolRegistry
    participant Sec as Security Layer

    User->>CLI: Prompt ("Fix failing calc tests")
    CLI->>Ctx: maybe_compact(messages)
    CLI->>Loop: agent_loop(messages, client, registry)
    loop Up to max_steps (default 20)
        Loop->>LLM: chat(messages, registry.schemas())
        LLM-->>Loop: LLMResponse
        Loop->>Loop: messages.append(to_assistant_message())
        alt No tool_calls (plain text answer)
            Loop-->>CLI: return response.content
        else One or more tool_calls
            loop For each ToolCall(id, name, arguments)
                Loop->>Reg: execute(name, arguments)
                Reg->>Reg: JSON parse + schema type check
                Reg->>Sec: resolve_path() / approve() / execute_shell_command()
                Sec-->>Reg: output or SecurityError / Denied
                Reg-->>Loop: string result (truncated <= 10,000 chars)
                Loop->>Loop: messages.append({role: "tool", tool_call_id: id, content})
            end
            Loop->>Ctx: mid_loop_compaction_hook(messages)
        end
    end
    CLI-->>User: Print final answer to stdout
```

### Critical History Invariants
- `messages[0]` is **always** `{"role": "system", "content": ...}`.
- Whenever an `assistant` message contains `tool_calls` (`N` calls), the immediately following `N` messages in `messages` **must** be `{"role": "tool", "tool_call_id": <matching id>, "content": "<string>"}`.
- Even when `max_steps` is reached, `agent_loop()` finishes appending all `tool` responses for the final round before returning, leaving `messages` structurally valid for subsequent REPL turns.

---

## 5. Tool Registry (`harness/tools/registry.py`)

Each tool is constructed by a factory function (`make_read_file_tool`, `make_write_file_tool`, etc.) returning a frozen `ToolDefinition(name, description, parameters, handler, requires_permission)`.

`ToolRegistry.execute(name, arguments_json)` enforces a 4-stage pipeline:
1. **Lookup:** Unknown tool names return `"Error: unknown tool '<name>'. Available tools: ..."`.
2. **JSON Deserialization:** Malformed `arguments_json` returns `"Error: invalid JSON arguments..."`.
3. **Schema Validation:** Checks `required` keys and JSON types (`string`, `boolean`, `integer`, `number`, `object`, `array`).
4. **Exception-Safe Execution:** Catches `SecurityError`, `ToolError`, `HarnessError`, `OSError`, and unexpected exceptions, always returning an informative `"Error: ..."` or `"Denied: ..."` string so the model can self-correct.

---

## 6. Skills Architecture & Progressive Disclosure (`harness/skills/`)

```text
System Prompt (Always Sent — ~15 tokens per skill):
  - explain-code: Explain a source file, function, or module clearly step by step...
  - project-stats: Count files and lines of code across the workspace...
  - write-tests: Design and write comprehensive unit tests...

Full SKILL.md Body (Loaded ONLY when needed):
  Triggered either by user (`/project-stats`) or model (`use_skill({"name": "project-stats"})`)
  -> Injects `Skill folder: skills/project-stats`, supporting script paths, and Markdown instructions.
```

Why progressive disclosure matters:
- **Token efficiency:** 30 skills cost ~450 tokens in the system prompt instead of ~25,000 tokens.
- **Signal-to-noise:** Irrelevant domain instructions never distract the model during unrelated tasks.

---

## 7. Subagent Isolation (`harness/tools/run_subagent.py`)

```mermaid
flowchart LR
    subgraph PARENT["Parent Conversation History"]
        P1["system"] --> P2["user: Fix auth bug"]
        P2 --> P3["assistant: run_subagent('Find login handler')"]
        P3 --> P4["tool: 'Checked in src/auth.py:42'"]
        P4 --> P5["assistant: Final fix applied"]
    end

    subgraph CHILD["Temporary Subagent History (Discarded)"]
        C1["system (is_subagent=True)"] --> C2["user: Find login handler"]
        C2 --> C3["assistant: read_file(a.py) ... read_file(z.py)"]
        C3 --> C4["assistant: 'Checked in src/auth.py:42'"]
    end

    P3 -. spawns .-> C1
    C4 -. returns concise string .-> P4
```

- **Fresh Context:** `sub_messages` starts with `[system, user(task)]`—no parent messages leak in, and intermediate child tool outputs are discarded on return.
- **No Recursion:** `child_registry = parent_registry.without("run_subagent")` removes `run_subagent` from both tool schemas and execution handlers.
- **Shared Security:** Child tools share the parent's `WorkspacePaths` and `PermissionManager`.

---

## 8. `AGENTS.md` Discovery & Trust Hierarchy (`harness/instructions/agents_md.py`)

`AgentsInstructionLoader` scans the workspace for root `AGENTS.md` and nested `<subdir>/AGENTS.md` files (bounded to depth 4, 64 KiB, validated through `WorkspacePaths`):

1. **System Security & Python Guards** (Highest priority — immutable)
2. **Explicit User Request**
3. **Nested `<subdir>/AGENTS.md`** (applies to files inside `<subdir>/`, surfaced contextually once on `read_file`)
4. **Root `AGENTS.md`** (workspace-wide defaults)

---

## 9. Context Compaction (`harness/agent/context.py`)

When `estimate_messages_tokens(messages)` (`len(json.dumps(messages)) // 4`) exceeds `LLM_CONTEXT_LIMIT`:

1. Leading `system` message(s) are pinned at index `0`.
2. Remaining messages are partitioned via `group_into_turns()` exclusively at `role == "user"` boundaries so `assistant(tool_calls)` and `tool` result messages are **never split apart**.
3. Older turn groups are sent to `client.chat(..., tools=None)` with `COMPACTION_SYSTEM_PROMPT` to produce a structured summary (falling back to `build_fallback_summary()` if the API call fails).
4. History is rebuilt in place as:
   `[system, user("[Compacted summary...]\n..."), assistant("Understood..."), ...recent_turns, newest_user_turn]`.
5. During very long single-turn loops (> `1.2 * LLM_CONTEXT_LIMIT`), `mid_loop_compaction_hook` compacts older atomic `[assistant(tool_calls), tool...]` step bundles while keeping the active user goal and latest tool steps intact.
