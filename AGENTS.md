# Repository Guidelines (`AGENTS.md`)

- **Language & Compatibility:** Target Python 3.8+ using standard library modules only (`urllib.request`, `json`, `subprocess`, `dataclasses`, `typing`, `unittest`).
- **Architecture:** Keep modules inside `harness/` single-purpose (`config`, `llm`, `agent`, `tools`, `security`, `skills`, `instructions`, `utils`).
- **Protected Starters & Contract Tests:** Do not modify `starter/python/main.py`, `starter/javascript/index.js`, or weaken `tests/cases.py` / `tests/run.py`.
- **Testing Commands:**
  - Contract suite: `python tests/run.py all` and `python tests/run.py 5`
  - Unit suite: `python -m unittest discover -s tests/unit -v`
- **Security:** Never hardcode or commit API keys; validate all file paths through `WorkspacePaths` and require `PermissionManager` approval for `write_file` and `run_command`.
