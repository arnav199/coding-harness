# PR 09 — Security Hardening and Integration Testing

- **Branch:** `security/hardening`
- **Base Branch:** `feature/phase-5c-context-compaction` (PR 08)
- **Status:** Ready for Review (Local Stacked Branch)

## 1. Title
`test(security): harden path/git/ADS boundaries and add adversarial security + E2E suites`

## 2. Problem Statement
Before release, an AI coding harness that executes file mutations and shell commands must be validated against realistic attack vectors (NTFS Alternate Data Streams, Windows reserved device names, `.git/config` Personal Access Token exfiltration, `.git/hooks` RCE persistence, nested directory secrets, symlink directory writes, SSRF `file://` URLs, and prompt injection through `AGENTS.md` / `README.md`) as well as end-to-end multi-step debugging workflows.

## 3. Objectives
- Block `.git/` reads in addition to writes so embedded git remote PATs in `.git/config` cannot be read via `read_file`.
- Block NTFS Alternate Data Streams (`file.txt:$DATA`) and Windows reserved DOS device names (`CON`, `NUL`, `LPT1`, `COM1`..`COM9`).
- Create a dedicated adversarial security suite (`tests/security/test_security_suite.py`).
- Create end-to-end multi-tool integration tests (`tests/integration/test_e2e_workflows.py`) solving all 5 bugs in `examples/playground` and an opt-in live-provider test harness (`tests/integration/test_live_provider.py`).

## 4. Implementation Details
- `harness/security/paths.py`: Added NTFS Alternate Data Stream colon guard, `_WINDOWS_RESERVED_STEMS` check, and unified `.git/` read+write access blocking.
- `tests/security/test_security_suite.py`: Added 6 adversarial security test cases covering traversal/ADS/device payloads, `.git/config` PAT protection + `.git/hooks` write blocking, nested secret files, prompt injection via `AGENTS.md` & `README.md`, `file://` SSRF blocking, and symlink directory write escape blocking.
- `tests/integration/test_e2e_workflows.py`: Added full end-to-end test copying `examples/playground`, reading files, running failing `unittest`, writing fixes with interactive `[y/N]` approvals, re-running passing `unittest` (12/12 passing), and verifying multi-turn REPL integration (`/skill` + `run_subagent` + `/tokens` + `/compact`).
- `tests/integration/test_live_provider.py`: Added opt-in live API round-trip test gated on `HARNESS_LIVE_TEST=1`.

## 5. Files Modified
- `harness/security/paths.py` (updated)
- `tests/security/__init__.py` (created)
- `tests/security/test_security_suite.py` (created)
- `tests/integration/__init__.py` (created)
- `tests/integration/test_e2e_workflows.py` (created)
- `tests/integration/test_live_provider.py` (created)
- `docs/AUDIT_AND_ROADMAP.md` (updated)
- `docs/prs/PR-09-security-and-integration.md` (created)

## 6. Architectural Decisions
- **Defense-in-Depth Deterministic Enforcement:** Security tests explicitly simulate an LLM that has *already* been compromised by prompt injection (emitting `read_file(".env")`, `write_file("../escaped.txt")`, and `run_command(...)` simultaneously) and prove that Python-layer guards block every unauthorized action independently of model alignment.

## 7. Tests Added or Modified
- 6 security test methods in `tests/security/test_security_suite.py`
- 2 E2E integration tests in `tests/integration/test_e2e_workflows.py`
- 1 opt-in live provider test in `tests/integration/test_live_provider.py` (skipped cleanly when `HARNESS_LIVE_TEST != "1"`)

## 8. Test Execution Results
- Contract tests (`python tests/run.py 0 1 2 3 4 5`): **57 passed, 0 failed**
- Unit + Security + Integration suite (`python -m unittest discover -s tests -p "test_*.py" -v`): **41 passed, 1 skipped (live provider requires API key), 0 failed**

## 9. Security Considerations
- Blocking `.git/config` reads closes a subtle credential-theft vector when repositories are cloned with HTTPS Personal Access Tokens.
- Blocking Windows DOS device stems (`CON`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`) and NTFS ADS colons prevents device-handle hangs and hidden stream writes on Windows hosts.

## 10. Terminal Output
```text
Ran 42 tests in ~6s
OK (skipped=1)
```

## 11. Known Limitations
- Arbitrary shell commands approved by the user (`y` or `--yes`) execute with the current OS user's permissions rather than inside an OS container/VM. Documented thoroughly in `docs/SECURITY.md` (PR 10).

## 12. Manual Testing Instructions
```bash
python -m unittest discover -s tests -p "test_*.py" -v
python tests/run.py all
python tests/run.py 5
```
