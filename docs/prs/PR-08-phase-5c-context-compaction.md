# PR 08 — Phase 5C: Context Compaction

- **Branch:** `feature/phase-5c-context-compaction`
- **Base Branch:** `feature/phase-5b-agents-md` (PR 07)
- **Status:** Ready for Review (Local Stacked Branch)

## 1. Title
`feat(context): add token estimation, turn-safe LLM context compaction, /compact, and /tokens`

## 2. Problem Statement
Because stateless Chat Completions APIs resend the entire `messages` list on every turn, long sessions eventually exceed model context windows or provider token-per-minute limits. Naive message slicing breaks API invariants if an `assistant` `tool_calls` message is separated from its answering `role: "tool"` messages.

## 3. Objectives
- Track approximate conversation token consumption against `LLM_CONTEXT_LIMIT` (default `100000`).
- Partition messages into atomic user turns and tool-call bundles so `tool_calls` and `tool` responses are never orphaned.
- Summarize older turns via a tool-free LLM request while preserving `system` instructions, recent turns within budget, and the newest user message.
- Gracefully fall back to a deterministic local extractive summary if the summarization LLM call fails.
- Support mid-loop compaction (`post_step_hook`) for giant multi-step tasks plus `/tokens` and `/compact` slash commands.

## 4. Implementation Details
- `harness/agent/context.py`: Implemented `estimate_messages_tokens()`, `group_into_turns()`, `group_into_atomic_steps()`, `build_fallback_summary()`, and `ContextManager` (`maybe_compact` & `mid_loop_compaction_hook`).
- `harness/main.py`: Wired `ContextManager` before `agent_loop()` and into `post_step_hook`, added `/tokens` and `/compact`, and updated `/help`.

## 5. Files Modified
- `harness/agent/context.py` (created)
- `harness/main.py` (updated)
- `tests/unit/test_phase5c_compaction.py` (created)
- `docs/AUDIT_AND_ROADMAP.md` (updated)
- `docs/prs/PR-08-phase-5c-context-compaction.md` (created)

## 6. Architectural Decisions
- **Turn-Boundary Cutting:** `group_into_turns()` splits exclusively right before `role == "user"` messages, mathematically guaranteeing no `role == "tool"` message is ever left without its preceding `assistant` `tool_calls` message.
- **Tool-Free Summarization Request + Deterministic Fallback:** Summarization passes `tools=None` so the model answers with plain summary text instead of invoking tools, and falls back to `build_fallback_summary()` on network/API errors.

## 7. Tests Added or Modified
- Added `tests/unit/test_phase5c_compaction.py` (2 unit tests verifying tool-call pairing preservation during compaction and graceful fallback on HTTP 500 summarization failure).

## 8. Test Execution Results
- Phase 5 contract tests (`python tests/run.py 5`): **5 passed, 0 failed** (57/57 cumulative across Phases 0–5)
- Unit tests (`python -m unittest discover -s tests/unit -v`): **33 passed, 0 failed**

## 9. Security Considerations
- System prompt (`messages[0]`) is never modified or summarized during compaction, preserving core security rules across arbitrarily long sessions.

## 10. Terminal Output
```text
Phase 5 - Stretch goals (optional)
  [PASS] [subagent] advertises run_subagent(task)
  [PASS] [subagent] runs the task in a FRESH conversation and returns only its final answer
  [PASS] [subagent] the subagent cannot spawn more subagents
  [PASS] [AGENTS.md] project instructions are added to the system prompt
  [PASS] [compaction] long chats are compacted to stay under LLM_CONTEXT_LIMIT
============================================================
5 passed, 0 failed
```

## 11. Known Limitations
- Token estimation uses `len(json.dumps(messages)) // 4` rather than provider-specific BPE tokenizers (avoiding heavy external tokenizer dependencies while remaining well-calibrated within ~15–20%).

## 12. Manual Testing Instructions
```bash
LLM_CONTEXT_LIMIT=1500 python harness/main.py
> /tokens
> /compact
python tests/run.py 5
python tests/run.py all
```
