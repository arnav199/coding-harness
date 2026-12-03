# PR 06 — Phase 5A: Subagents

- **Branch:** `feature/phase-5a-subagents`
- **Base Branch:** `feature/phase-4-skills` (PR 05)
- **Status:** Ready for Review (Local Stacked Branch)

## 1. Title
`feat(subagent): implement isolated run_subagent tool with recursion and permission guards`

## 2. Problem Statement
Broad repository exploration (for example reading 10–15 files to locate where an authentication check lives) leaves every intermediate file read permanently inside the main conversation history, inflating token usage on every subsequent turn. Delegating self-contained research subtasks to an isolated subagent keeps the parent context compact.

## 3. Objectives
- Implement `run_subagent(task)` starting a fresh `[system, user(task)]` conversation.
- Prevent recursive subagent spawning both at schema advertisement time and at `ToolRegistry` execution time.
- Preserve parent `WorkspacePaths` and `PermissionManager` enforcement inside subagents.
- Return only the concise final answer to the parent conversation.

## 4. Implementation Details
- `harness/tools/run_subagent.py`: Implemented `make_run_subagent_tool()` constructing `child_registry = parent_registry.without("run_subagent")`, running `agent_loop()` on a fresh `sub_messages` list, and returning truncated final output.
- `harness/main.py`: Registered `run_subagent` with `build_system_prompt(..., is_subagent=True)` for child loops.

## 5. Files Modified
- `harness/tools/run_subagent.py` (created)
- `harness/main.py` (updated)
- `tests/unit/test_phase5a_subagents.py` (created)
- `docs/AUDIT_AND_ROADMAP.md` (updated)
- `docs/prs/PR-06-phase-5a-subagents.md` (created)

## 6. Architectural Decisions
- **Reuse `agent_loop()` + `ToolRegistry.without()`:** Rather than duplicating loop machinery, a subagent is simply `agent_loop()` invoked with an empty message list and `parent_registry.without("run_subagent")`.
- **No Privilege Escalation:** Subagent tools reference the parent's `WorkspacePaths` and `PermissionManager`, so a subagent can never bypass `[y/N]` user approval or escape the workspace.

## 7. Tests Added or Modified
- Added `tests/unit/test_phase5a_subagents.py` (2 unit tests verifying context isolation, double-layer recursion blocking, and permission inheritance).

## 8. Test Execution Results
- Phase 5A contract tests (`python tests/run.py 5 -k subagent`): **3 passed, 0 failed** (55/55 cumulative across Phases 0–5A)
- Unit tests (`python -m unittest discover -s tests/unit -v`): **28 passed, 0 failed**

## 9. Security Considerations
- Recursive subagent fork-bombs are impossible because `run_subagent` is absent from `child_registry`.
- Subagents are bounded by `max_steps=min(settings.max_steps, 15)` and output truncation.

## 10. Terminal Output
```text
Phase 5 - Stretch goals (optional)
  [PASS] [subagent] advertises run_subagent(task)
  [PASS] [subagent] runs the task in a FRESH conversation and returns only its final answer
  [PASS] [subagent] the subagent cannot spawn more subagents
============================================================
3 passed, 0 failed
```

## 11. Known Limitations
- `AGENTS.md` instruction discovery and context compaction arrive in PR 07 and PR 08.

## 12. Manual Testing Instructions
```bash
python tests/run.py 5 -k subagent
python -m unittest -v tests/unit/test_phase5a_subagents.py
```
