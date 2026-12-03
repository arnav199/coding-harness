# Contributing to AI Coding Harness

Thank you for contributing! Please follow these engineering practices to keep the codebase modular, secure, and interview-readable.

## 1. Non-Negotiable Ground Rules

- **Standard Library First:** Target Python 3.8+ without introducing external agent frameworks (no LangChain, LlamaIndex, or OpenAI Agents SDK) or unnecessary packages.
- **Preserve Starters & Contract Tests:** Do not delete or weaken `tests/cases.py`, `tests/run.py`, `starter/python/main.py`, or `starter/javascript/index.js`.
- **Never Commit Secrets:** `.env`, `.env.*` (except `.env.example`), `.pem`, and `.key` files must never be staged or hardcoded in source or tests.
- **Enforce Security in Python, Not Just Prompts:** Any new file path must be validated through `WorkspacePaths.resolve_path()`, and any state-mutating operation must check `PermissionManager.approve()`.

## 2. Branch & Commit Workflow

1. Create a focused branch off the appropriate base branch:
   - `feature/<short-topic>`
   - `fix/<short-topic>`
   - `security/<short-topic>`
   - `docs/<short-topic>`
2. Follow **Conventional Commits**:
   - `feat(tools): add list_files workspace browser tool`
   - `fix(context): preserve multi-tool ordering during mid-loop compaction`
   - `test(security): cover symlink parent directories on write_file`
   - `docs(guide): add sequence diagram for use_skill`
3. Never push directly to `main` or force-push shared history.

## 3. Pre-PR Verification Checklist

Run both test suites from the repository root before opening a PR:

```bash
python tests/run.py all
python tests/run.py 5
python -m unittest discover -s tests -p "test_*.py" -v
```

Confirm `git status` is clean and complete every section of `.github/PULL_REQUEST_TEMPLATE.md`.
