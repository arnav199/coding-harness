# PR 07 — Phase 5B: `AGENTS.md` Support

- **Branch:** `feature/phase-5b-agents-md`
- **Base Branch:** `feature/phase-5a-subagents` (PR 06)
- **Status:** Ready for Review (Local Stacked Branch)

## 1. Title
`feat(instructions): add root and nested AGENTS.md discovery with precedence and trust framing`

## 2. Problem Statement
Projects maintain repository-specific conventions (test runners, formatting rules, module boundaries) inside `AGENTS.md`. A coding assistant must automatically discover root and nested directory `AGENTS.md` files, apply directory-specific rules with clear precedence, and ensure untrusted project `AGENTS.md` files can never override system safety policies or escape workspace boundaries via symlinks.

## 3. Objectives
- Discover workspace-root `AGENTS.md` and nested `<subdir>/AGENTS.md` files safely within `WorkspacePaths`.
- Apply root -> nested directory scope precedence and surface nested scopes automatically when reading files in those subdirectories.
- Handle missing, empty, binary, non-UTF-8, oversized, or symlink-escaped `AGENTS.md` files gracefully.
- Frame repository instructions explicitly as untrusted project conventions subordinate to system security rules.

## 4. Implementation Details
- `harness/instructions/agents_md.py`: Implemented `AgentsInstructionLoader` discovering root and nested `AGENTS.md` files (bounded depth/size), `applicable_for_path()` precedence chains, `format_for_system_prompt()`, and one-time `read_file_context_hook()` attachment for nested scopes.
- `harness/main.py`: Wired `AgentsInstructionLoader` into `build_system_prompt()`, `read_file`, and `run_subagent`.
- `AGENTS.md`: Added repository guidelines for `coding-harness` itself.

## 5. Files Modified
- `harness/instructions/__init__.py` (created)
- `harness/instructions/agents_md.py` (created)
- `harness/main.py` (updated)
- `AGENTS.md` (created)
- `tests/unit/test_phase5b_agents_md.py` (created)
- `docs/AUDIT_AND_ROADMAP.md` (updated)
- `docs/prs/PR-07-phase-5b-agents-md.md` (created)

## 6. Architectural Decisions
- **Untrusted Framing + Code-Enforced Security:** `AGENTS.md` is framed in the system prompt as untrusted repository guidance, and actual security boundaries (`WorkspacePaths`, `PermissionManager`) live in deterministic Python code that never consults `AGENTS.md`.
- **Hybrid Root + Contextual Nested Loading:** Root `AGENTS.md` is always present in the system prompt; nested `<subdir>/AGENTS.md` scopes are summarized upfront and attached in full once when `read_file` accesses files under `<subdir>/`.

## 7. Tests Added or Modified
- Added `tests/unit/test_phase5b_agents_md.py` (3 unit tests covering missing `AGENTS.md`, root + nested precedence & one-time contextual read hook, and binary / symlink-escaped `AGENTS.md` rejection).

## 8. Test Execution Results
- Phase 5B contract test (`python tests/run.py 5 -k AGENTS.md`): **1 passed, 0 failed** (56/56 cumulative across Phases 0–5B)
- Unit tests (`python -m unittest discover -s tests/unit -v`): **31 passed, 0 failed**

## 9. Security Considerations
- Every `AGENTS.md` file passes through `WorkspacePaths.resolve_path()`, preventing symlink `AGENTS.md -> /etc/passwd` prompt exfiltration.
- Binary (`\x00`) and oversized (>64 KiB) files are rejected/capped safely.

## 10. Terminal Output
```text
Phase 5 - Stretch goals (optional)
  [PASS] [AGENTS.md] project instructions are added to the system prompt
============================================================
1 passed, 0 failed
```

## 11. Known Limitations
- Context compaction arrives in PR 08 (`feature/phase-5c-context-compaction`).

## 12. Manual Testing Instructions
```bash
python tests/run.py 5 -k AGENTS.md
python -m unittest -v tests/unit/test_phase5b_agents_md.py
```
