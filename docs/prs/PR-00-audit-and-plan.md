# PR 00 — Repository Audit and Implementation Plan

- **Branch:** `docs/repo-audit-plan`
- **Base Branch:** `main`
- **Status:** Ready for Review (Local Stacked Branch)

## 1. Title
`docs(plan): add repository audit, modular architecture blueprint, and stacked PR roadmap`

## 2. Problem Statement
The `coding-harness` repository starts as an educational workshop skeleton containing only a 119-line Phase 0 starter script (`starter/python/main.py`), workshop phase guides, and a black-box mock-LLM test runner (`tests/run.py`). Before building a full modular AI coding assistant in `harness/`, we need an explicit gap analysis against `docs/contract.md`, a clean module architecture, hardened `.gitignore` rules, and `harness.json` configured for automated test execution.

## 3. Objectives
- Inspect all existing documentation, starter files, playground examples, skills, and test cases without altering existing starters or tests.
- Document every functional and security gap across Phases 0–5.
- Define a single-responsibility Python package layout under `harness/`.
- Establish the 11-branch stacked PR workflow (`PR 00` through `PR 10`).
- Configure `harness.json` and harden `.gitignore` against accidental credential or cache commits.

## 4. Implementation Details
- Added `docs/AUDIT_AND_ROADMAP.md` detailing the repository audit, phase-by-phase gap analysis, target directory layout, Mermaid stacked-PR dependency graph, and progress tracker.
- Created `harness.json` pointing to `["python", "harness/main.py"]` while leaving `harness.example.json`, `starter/python/main.py`, `starter/javascript/index.js`, and `tests/*` untouched.
- Expanded `.gitignore` to cover `.env.*` (with `!.env.example` exception), `*.pem`, `*.key`, virtual environments (`.venv/`, `venv/`, `env/`), bytecode, and test/typechecker caches.

## 5. Files Modified
- `.gitignore` (updated)
- `harness.json` (created)
- `docs/AUDIT_AND_ROADMAP.md` (created)
- `docs/prs/PR-00-audit-and-plan.md` (created)

## 6. Architectural Decisions
- **Preserve Starters Untouched:** `starter/python/main.py` and `starter/javascript/index.js` remain intact as baseline references; all production code lives under `harness/`.
- **Zero External Runtime Dependencies:** Use Python 3.8+ standard library (`urllib.request`, `json`, `subprocess`, `pathlib`, `dataclasses`, `typing`) so the harness runs anywhere Python is installed without fragile third-party agent frameworks.
- **Stacked Feature Branches:** Each phase builds cleanly on the preceding branch while `main` stays untouched until explicit merge approval.

## 7. Tests Added or Modified
- None in PR 00 (planning and repository configuration PR; existing `tests/` verified by inspection).

## 8. Test Execution Results
- Audited all 46 contract test cases in `tests/cases.py` (Phase 0: 8, Phase 1: 5, Phase 2: 12, Phase 3: 14, Phase 4: 12, Phase 5: 5 — total 56 `@case` checks across Phases 0–5).
- Execution begins in PR 01 once `harness/main.py` is created.

## 9. Security Considerations
- Hardened `.gitignore` before any development or testing begins so `.env`, `.env.local`, `.pem`, and `.key` files cannot be staged accidentally.
- Identified critical Windows & POSIX process-tree timeout cleanup and symlink workspace escape vectors to address in `harness/security/`.

## 10. Terminal Output
```text
$ git checkout -b docs/repo-audit-plan
Switched to a new branch 'docs/repo-audit-plan'
```

## 11. Known Limitations
- `harness/main.py` is introduced in PR 01 (`feature/phase-0-llm-client`).

## 12. Manual Testing Instructions
1. Inspect `docs/AUDIT_AND_ROADMAP.md` for the architecture and stacked PR dependency graph.
2. Verify `git status` and `git diff main..docs/repo-audit-plan` confirm no starter or test files were modified.
