# PR 02 — Phase 1: Tool Registry and `read_file`

- **Branch:** `feature/phase-1-tools`
- **Base Branch:** `feature/phase-0-llm-client` (PR 01)
- **Status:** Ready for Review (Local Stacked Branch)

## 1. Title
`feat(tools): implement ToolRegistry, workspace path confinement, and read_file tool`

## 2. Problem Statement
An LLM cannot inspect files on disk by itself; it can only emit structured tool-call requests. Without a strict workspace-scoped file boundary and JSON Schema tool registry, offering file reads to an LLM risks path traversal (`../../`), symbolic-link escapes, `.env` credential exfiltration, binary file crashes, or HTTP 400 errors from malformed tool-call history messages.

## 3. Objectives
- Build a reusable `ToolRegistry` that exports OpenAI-compatible JSON Schemas, validates argument types/required fields, and converts all runtime failures into model-readable `Error: ...` messages.
- Enforce strict filesystem boundaries via `WorkspacePaths` (`os.path.realpath` + `os.path.commonpath`), blocking path traversal, symlinks outside the workspace, and default access to `.env` / private key files.
- Implement `read_file(path)` handling missing files, directories, binary files, non-UTF-8 files, and large-file truncation.
- Support multiple tool calls in a single response and echo clean `assistant` + `tool` messages back to the model.

## 4. Implementation Details
- `harness/security/paths.py`: Added `WorkspacePaths` with canonical `realpath` validation, cross-drive protection, sensitive-filename denylist (`.env`, `.env.*`, `*.pem`, `*.key`, SSH keys, while permitting `.env.example`), `.git` write guard, and `truncate_output()`.
- `harness/tools/registry.py`: Added `ToolDefinition`, `validate_tool_arguments()`, and `ToolRegistry` (`register`, `schemas`, `without`, `execute`).
- `harness/tools/read_file.py`: Implemented `make_read_file_tool()` with 512 KiB raw read cap, null-byte binary detection, UTF-8 decoding, and 10,000-character output truncation.
- `harness/main.py`: Registered `read_file`, advertised schemas in `LLMClient.chat()`, logged tool invocations to `stderr`, and executed single-round tool calls.

## 5. Files Modified
- `harness/security/__init__.py` (created)
- `harness/security/paths.py` (created)
- `harness/tools/__init__.py` (created)
- `harness/tools/registry.py` (created)
- `harness/tools/read_file.py` (created)
- `harness/main.py` (updated)
- `tests/unit/test_phase1_tools.py` (created)
- `docs/AUDIT_AND_ROADMAP.md` (updated)
- `docs/prs/PR-02-phase-1-tools.md` (created)

## 6. Architectural Decisions
- **Separation of Decision and Execution:** The LLM only proposes `ToolCall(id, name, arguments)`. `ToolRegistry` parses JSON, validates types, delegates to `WorkspacePaths`, and guarantees a string return value.
- **Keep `arguments` as Wire String in History:** `LLMResponse.to_assistant_message()` keeps `tool_calls[].function.arguments` as a JSON string while stripping non-standard provider metadata (`reasoning`, `refusal`) to prevent HTTP 400 errors on strict providers.

## 7. Tests Added or Modified
- Added `tests/unit/test_phase1_tools.py` (6 unit test methods covering valid reads, missing files & directories, path traversal & null bytes, symlink escapes, `.env` secret blocking vs `.env.example` allowance, binary detection, malformed JSON, missing arguments, type mismatches, and unknown tools).

## 8. Test Execution Results
- Contract tests (`python tests/run.py 0 1`): **13 passed, 0 failed** (Phase 0: 8/8, Phase 1: 5/5)
- Unit tests (`test_phase0_config_llm` + `test_phase1_tools`): **14 passed, 0 failed**

## 9. Security Considerations
- `os.path.realpath()` resolves intermediate and leaf symbolic links before `os.path.commonpath()` checks workspace containment.
- `.env` and private keys (`.pem`, `.key`, `id_rsa`, `id_ed25519`, `.netrc`, `.pypirc`) are blocked by default so prompt injection in a README cannot exfiltrate credentials.

## 10. Terminal Output
```text
Phase 1 - Tools: advertise and execute
  [PASS] advertises a read_file tool with a valid JSON Schema
  [PASS] after a tool call, sends a second request to the model
  [PASS] echoes the assistant's tool_calls message back in the history
  [PASS] sends the file contents back as a 'tool' message with the matching tool_call_id
  [PASS] prints the model's final answer
============================================================
5 passed, 0 failed
```

## 11. Known Limitations
- Phase 1 executes a single tool-call turn; multi-step iterative tool execution, chat memory, and slash commands arrive in PR 03 (`feature/phase-2-agent-loop`).

## 12. Manual Testing Instructions
```bash
python harness/main.py -p "What is in README.md? Summarize in two sentences."
python tests/run.py 0 1
python -m unittest -v tests/unit/test_phase1_tools.py
```
