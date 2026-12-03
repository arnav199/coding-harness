# PR 04 — Phase 3: File Writing, Command Execution and Permissions

- **Branch:** `feature/phase-3-execution-safety`
- **Base Branch:** `feature/phase-2-agent-loop` (PR 03)
- **Status:** Ready for Review (Local Stacked Branch)

## 1. Title
`feat(security): add write_file, run_command, process-tree timeouts, and user permission gates`

## 2. Problem Statement
Once an AI agent can modify files and execute shell commands, mistakes or prompt injections can overwrite source files, exfiltrate secrets, hang indefinitely on blocking child processes, flood context windows with multi-megabyte output, or execute unwanted commands without user consent.

## 3. Objectives
- Implement `write_file(path, content)` creating parent folders safely while enforcing workspace, symlink, `.env`, and `.git` boundaries.
- Implement `run_command(command)` running inside the workspace directory, capturing exit codes, `stdout`, and `stderr`, truncating output to ~10,000 characters, and terminating entire child process trees on `LLM_COMMAND_TIMEOUT`.
- Implement `PermissionManager` requiring explicit `[y/N]` user approval (default-deny on `n`, empty input, or EOF) with `--yes` automation support across both `-p` and REPL chat modes.

## 4. Implementation Details
- `harness/security/permissions.py`: Implemented `PermissionManager` reading from the same shared `sys.stdin` reader as REPL chat mode, flushing prompts immediately, defaulting to deny on EOF/non-`y`/`yes`, and honoring `--yes`.
- `harness/security/execution.py`: Implemented `execute_shell_command()` with `stdin=subprocess.DEVNULL`, `LLM_API_KEY` environment scrubbing for child processes, Windows NT Job Objects (`CreateJobObjectW` / `TerminateJobObject`) + `taskkill /F /T` fallback on Windows, and `start_new_session=True` + `os.killpg` on POSIX.
- `harness/tools/write_file.py`: Implemented `make_write_file_tool()` checking path boundaries BEFORE prompting the user, re-verifying canonical paths after `os.makedirs()`, and returning concise confirmation messages.
- `harness/tools/run_command.py`: Implemented `make_run_command_tool()` combining `exit code`, `stdout`, and `stderr` with 10,000-character truncation and clear timeout messages.
- `harness/main.py`: Wired `PermissionManager`, `write_file`, and `run_command` into `build_tool_registry()`.

## 5. Files Modified
- `harness/security/permissions.py` (created)
- `harness/security/execution.py` (created)
- `harness/tools/write_file.py` (created)
- `harness/tools/run_command.py` (created)
- `harness/main.py` (updated)
- `tests/unit/test_phase3_execution_safety.py` (created)
- `docs/AUDIT_AND_ROADMAP.md` (updated)
- `docs/prs/PR-04-phase-3-execution-safety.md` (created)

## 6. Architectural Decisions
- **Validate Policy Before Prompting User:** `write_file` runs `WorkspacePaths.resolve_path(..., for_write=True)` *before* calling `PermissionManager.approve()`. Policy violations (`../`, `.env`, `.git/hooks`) are rejected automatically without relying on human vigilance.
- **Process-Tree Termination on Windows & POSIX:** Standard `subprocess.run(..., shell=True, timeout=...)` on Windows only kills `cmd.exe`, leaving grandchild processes holding stdout/stderr pipes open until they finish naturally. Using `taskkill /F /T /PID` (Windows) and `os.killpg` (POSIX) guarantees deterministic timeout recovery.
- **Scrubbing `LLM_API_KEY` from Child Environments:** `build_sanitized_env()` removes `LLM_API_KEY` before spawning `run_command` subprocesses so untrusted project scripts cannot read the harness's API credential from `os.environ`.

## 7. Tests Added or Modified
- Added `tests/unit/test_phase3_execution_safety.py` (4 comprehensive unit tests covering permission approve/deny/EOF, path traversal + `.env` + `.git/hooks` write blocking, child process-tree timeout termination, non-zero exit codes, `stderr` capture, and `LLM_API_KEY` scrubbing).

## 8. Test Execution Results
- Contract tests (`python tests/run.py 0 1 2 3`): **39 passed, 0 failed** (Phase 0: 8/8, Phase 1: 5/5, Phase 2: 12/12, Phase 3: 14/14)
- Unit tests (`python -m unittest discover -s tests/unit -v`): **22 passed, 0 failed**

## 9. Security Considerations
- **Important Non-Sandboxing Disclosure:** Arbitrary shell execution via `run_command` is gated by human approval, `cwd` scoping, timeout enforcement, and `LLM_API_KEY` env scrubbing, **not** kernel-level OS containerization/sandboxing. Once a user approves a shell command (or passes `--yes`), that command runs with the current OS user's permissions and could access files outside the workspace. Run `--yes` only inside disposable practice environments or containers.

## 10. Terminal Output
```text
Phase 3 - Write + command tools, with permissions
  [PASS] advertises write_file(path, content) and run_command(command)
  [PASS] write_file creates the file (and missing folders) with --yes
  [PASS] write_file overwrites an existing file
  [PASS] run_command runs a shell command and returns its output
  [PASS] run_command runs inside the project folder (current directory)
  [PASS] run_command includes stderr and the exit code
  [PASS] run_command times out long-running commands
  [PASS] run_command truncates huge output
  [PASS] asks permission before write_file - answering 'n' denies it
  [PASS] asks permission before write_file - answering 'y' allows it
  [PASS] asks permission before run_command - answering 'n' denies it
  [PASS] no answer at all (end of input) counts as 'no'
  [PASS] read_file does NOT ask for permission
  [PASS] permission prompts work in chat mode too
============================================================
39 passed, 0 failed
```

## 11. Known Limitations
- Reusable `SKILL.md` progressive disclosure arrives in PR 05 (`feature/phase-4-skills`).

## 12. Manual Testing Instructions
```bash
python tests/run.py 0 1 2 3
python -m unittest -v tests/unit/test_phase3_execution_safety.py
```
