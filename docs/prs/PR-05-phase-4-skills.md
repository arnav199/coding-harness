# PR 05 — Phase 4: Skills System

- **Branch:** `feature/phase-4-skills`
- **Base Branch:** `feature/phase-3-execution-safety` (PR 04)
- **Status:** Ready for Review (Local Stacked Branch)

## 1. Title
`feat(skills): implement progressive-disclosure SKILL.md system, use_skill tool, and bundled skills`

## 2. Problem Statement
Putting multi-page domain instructions (code explanations, test authoring conventions, statistics scripts, security checklists) permanently into the system prompt wastes tokens on every turn and dilutes model focus. We need a reusable **progressive disclosure** skills system where only concise `name: description` summaries appear in the system prompt and full instructions + supporting resources are loaded on demand by either the user (`/skill-name`) or the model (`use_skill`).

## 3. Objectives
- Discover `skills/*/SKILL.md` inside the workspace safely, parsing frontmatter metadata and optional bundled `scripts/` / `references/`.
- Advertise only skill names and descriptions in `build_system_prompt()` (never full `SKILL.md` bodies upfront).
- Support user invocation via `/skill-name [arguments]` (substituting `$ARGUMENTS` or appending `ARGUMENTS: ...`) and list skills in `/help`.
- Implement `use_skill(name, arguments?)` returning `Skill folder: skills/<folder>`, supporting resource paths, and full Markdown instructions.
- Bundle reusable example skills including `explain-code`, `write-tests`, `project-stats` (with deterministic Python counter script), and `security-audit`.

## 4. Implementation Details
- `harness/skills/parser.py`: Implemented `parse_frontmatter()` (CRLF-safe, resilient to unclosed fences, preserves inner `---` Markdown horizontal rules) and `render_skill_instructions()`.
- `harness/skills/loader.py`: Implemented `Skill` dataclass and `discover_skills()` enforcing `WorkspacePaths` containment on both `SKILL.md` and supporting files.
- `harness/tools/use_skill.py`: Added `make_use_skill_tool()` returning rendered skill text or helpful available-skill errors.
- `harness/main.py`: Wired `discover_skills()`, `/help` skill listing, `/<skill-name>` dispatch, and `use_skill` registration.
- `skills/` & `examples/skills/`: Added `explain-code` (with `references/explanation-checklist.md`), `write-tests` (with `references/unittest-patterns.md`), `project-stats` (with `scripts/stats.py`), and `security-audit`.

## 5. Files Modified
- `harness/skills/__init__.py` (created)
- `harness/skills/parser.py` (created)
- `harness/skills/loader.py` (created)
- `harness/tools/use_skill.py` (created)
- `harness/main.py` (updated)
- `skills/explain-code/SKILL.md` & `references/explanation-checklist.md` (created)
- `skills/write-tests/SKILL.md` & `references/unittest-patterns.md` (created)
- `skills/project-stats/SKILL.md` & `scripts/stats.py` (created)
- `skills/security-audit/SKILL.md` (created)
- `examples/skills/explain-code/SKILL.md` (created)
- `tests/unit/test_phase4_skills.py` (created)
- `docs/AUDIT_AND_ROADMAP.md` (updated)
- `docs/prs/PR-05-phase-4-skills.md` (created)

## 6. Architectural Decisions
- **Progressive Disclosure:** `build_system_prompt()` emits 1 line per skill (`- <name>: <description>`), keeping baseline prompt overhead tiny even with dozens of skills installed.
- **Deterministic Script Delegation (`project-stats`):** Demonstrates combining `use_skill` with `run_command` so tasks LLMs perform unreliably (line counting) are delegated to deterministic Python scripts.

## 7. Tests Added or Modified
- Added `tests/unit/test_phase4_skills.py` (4 unit tests covering CRLF/inner-rule/malformed frontmatter parsing, `$ARGUMENTS` substitution & fallback appending, progressive disclosure verification, `use_skill` execution, and bundled repository skill validation).

## 8. Test Execution Results
- Contract tests (`python tests/run.py all` — Phases 0–4): **52 passed, 0 failed** (Phase 0: 8, Phase 1: 5, Phase 2: 12, Phase 3: 14, Phase 4: 13)
- Unit tests (`python -m unittest discover -s tests/unit -v`): **26 passed, 0 failed**

## 9. Security Considerations
- Skill discovery validates every `SKILL.md` and supporting file through `WorkspacePaths.resolve_path()`, preventing symlinked skill folders from reading files outside the workspace.
- Oversized (>128 KiB) or binary `SKILL.md` files are skipped with a warning instead of crashing startup.

## 10. Terminal Output
```text
Phase 4 - Skills
  [PASS] advertises skill names + descriptions in the system prompt (not the full body)
  [PASS] works normally when there is no skills/ folder
  [PASS] /skill-name loads the skill's instructions into the conversation
  [PASS] /skill-name arguments replace $ARGUMENTS
  [PASS] /skill-name arguments are appended when there is no $ARGUMENTS
  [PASS] an unknown /command prints an error and does not call the model
  [PASS] /help also lists the available skills
  [PASS] skills work in chat mode and keep the conversation
  [PASS] advertises a use_skill(name) tool
  [PASS] the model can load a skill itself with use_skill
  [PASS] use_skill tells the model where the skill's folder is
  [PASS] use_skill with an unknown name returns an error
  [PASS] end-to-end: load a skill, then run its bundled script
============================================================
13 passed, 0 failed
```

## 11. Known Limitations
- Stretch goals (`run_subagent`, `AGENTS.md`, and context compaction) arrive in PR 06, PR 07, and PR 08.

## 12. Manual Testing Instructions
```bash
python harness/main.py -p "/help"
python skills/project-stats/scripts/stats.py
python tests/run.py all
```
