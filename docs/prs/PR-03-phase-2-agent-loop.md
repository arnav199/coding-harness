# PR 03 — Phase 2: Agent Loop and Conversation Management

- **Branch:** `feature/phase-2-agent-loop`
- **Base Branch:** `feature/phase-1-tools` (PR 02)
- **Status:** Ready for Review (Local Stacked Branch)

## 1. Title
`feat(agent): implement iterative agent_loop, system prompt, REPL chat mode, and slash commands`

## 2. Problem Statement
Real coding tasks require chaining multiple sequential and parallel tool calls, remembering conversation turns across a terminal session, orienting the model with operating-system and workspace context, preventing runaway infinite loops, and handling local control commands (`/help`, `/clear`, `/exit`) without wasting API calls.

## 3. Objectives
- Implement `agent_loop()` supporting iterative sequential tool calls, multi-tool parallel responses, `MAX_STEPS` termination (`20`), and non-fatal tool error recovery.
- Build an environment-aware system prompt (`build_system_prompt`) advertising workspace path, OS platform, tool usage guidelines, and untrusted-content safety boundaries.
- Implement interactive & piped REPL chat mode alongside `-p` one-shot mode through a single shared `handle_input_line()` router.
- Support `/help`, `/clear`, `/exit`, clean EOF termination, and `Unknown command: /word` handling.

## 4. Implementation Details
- `harness/agent/prompts.py`: Added `build_system_prompt()` with slots for workspace, OS, tool capabilities, progressive-disclosure skill summaries, `AGENTS.md`, and subagent roles.
- `harness/agent/loop.py`: Implemented `agent_loop()` with `max_steps` enforcement, per-call tool execution & `role: "tool"` pairing, and `post_step_hook` extension point.
- `harness/main.py`: Unified `-p` one-shot execution and `run_repl()` via `handle_input_line()` and `read_stdin_line()` (`sys.stdin.readline()` for exact EOF vs blank-line semantics).

## 5. Files Modified
- `harness/agent/__init__.py` (created)
- `harness/agent/prompts.py` (created)
- `harness/agent/loop.py` (created)
- `harness/main.py` (updated)
- `tests/unit/test_phase2_agent_loop.py` (created)
- `docs/AUDIT_AND_ROADMAP.md` (updated)
- `docs/prs/PR-03-phase-2-agent-loop.md` (created)

## 6. Architectural Decisions
- **Unified One-Shot & REPL Input Pipeline:** `-p "<input>"` passes through the exact same `handle_input_line()` function as interactive chat lines, guaranteeing slash commands and future skill commands behave identically in both modes.
- **`sys.stdin.readline()` Over `input()`:** Distinguishes blank lines (`"\n"`) from EOF (`""`) cleanly and prepares a single shared `stdin` stream for Phase 3 permission prompts in piped mode.
- **Step-Cap History Integrity:** When `max_steps` is reached, all tool results from the final round are appended before returning so `messages` never ends with an unanswered `tool_calls` message.

## 7. Tests Added or Modified
- Added `tests/unit/test_phase2_agent_loop.py` (4 unit tests covering system prompt generation, parallel + sequential tool calls, `max_steps` cap history integrity, and `/help`, `/clear`, `/unknowncmd`, and EOF in `run_repl`).

## 8. Test Execution Results
- Contract tests (`python tests/run.py 0 1 2`): **25 passed, 0 failed** (Phase 0: 8/8, Phase 1: 5/5, Phase 2: 12/12)
- Unit tests (`python -m unittest discover -s tests/unit -v`): **18 passed, 0 failed**

## 9. Security Considerations
- Enforced `max_steps` (default `20`, configurable via `LLM_MAX_STEPS`) to prevent runaway token exhaustion or infinite tool loops.
- Explicit prompt-injection boundary added to `build_system_prompt()` instructing the model to treat file contents and tool outputs strictly as untrusted project data.

## 10. Terminal Output
```text
Phase 2 - The agent loop, chat mode and slash commands
  [PASS] loops through several tool calls in a row
  [PASS] handles several tool calls in ONE response
  [PASS] a failing tool sends an error back to the model instead of crashing
  [PASS] an unknown tool name is reported back to the model
  [PASS] stops after a maximum number of steps (no infinite loops)
  [PASS] sends a system prompt as the first message
  [PASS] chat mode: remembers earlier turns
  [PASS] chat mode: tools work inside chat too
  [PASS] chat mode: /exit quits without calling the model
  [PASS] chat mode: exits cleanly at end of input (EOF)
  [PASS] chat mode: /clear forgets the conversation
  [PASS] chat mode: /help lists the commands without calling the model
============================================================
12 passed, 0 failed
```

## 11. Known Limitations
- Read-only toolset so far (`read_file`); `write_file`, `run_command`, and user permission gates arrive in PR 04 (`feature/phase-3-execution-safety`).

## 12. Manual Testing Instructions
```bash
python harness/main.py
> Read README.md and tell me how many phases exist.
> /help
> /clear
> /exit
python tests/run.py 0 1 2
```
