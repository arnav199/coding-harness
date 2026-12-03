# PR 01 — Phase 0: LLM Client and Configuration

- **Branch:** `feature/phase-0-llm-client`
- **Base Branch:** `docs/repo-audit-plan` (PR 00)
- **Status:** Ready for Review (Local Stacked Branch)

## 1. Title
`feat(llm): implement configurable Chat Completions client, .env precedence, and Phase 0 CLI`

## 2. Problem Statement
The Phase 0 starter script (`starter/python/main.py`) hardcodes a single greeting prompt, lacks command-line flag handling (`-p` / `--yes`), crashes with Python tracebacks on HTTP 4xx/5xx or network errors, does not retry rate limits (`HTTP 429`), does not validate malformed JSON or missing response fields, and does not report token consumption to `stderr`.

## 3. Objectives
- Load `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, and optional timeout/context limits from `.env` files while strictly preserving OS environment precedence.
- Implement a provider-agnostic OpenAI-compatible Chat Completions client using Python's standard library (`urllib.request`).
- Handle HTTP errors (`400`, `401`, `403`, `404`, `429`, `5xx`), bounded rate-limit retries (`<= 5s` total wait), network failures, timeouts, malformed JSON, and unexpected API payloads cleanly.
- Support `-p "<prompt>"` CLI execution and print `[tokens: X in, Y out, Z total]` to `stderr`.
- Scrub API keys and `Bearer` tokens from diagnostic logs and error messages.

## 4. Implementation Details
- `harness/utils/errors.py`: Defined `HarnessError`, `ConfigError`, `LLMError` (with `status_code` and `retryable`), `SecurityError`, and `ToolError`.
- `harness/utils/logging.py`: Implemented `redact_secrets()` and `HarnessLogger` writing diagnostics and cumulative token counts exclusively to `stderr`.
- `harness/config/settings.py`: Implemented `load_dotenv()` (supporting comments, `export `, quotes, inline comments, and OS-first precedence) and frozen `Settings.from_env()`.
- `harness/llm/models.py`: Defined `TokenUsage`, `ToolCall`, `LLMResponse`, content-part normalization, and strict `to_assistant_message()` serialization.
- `harness/llm/client.py`: Implemented `LLMClient.chat()` with custom `User-Agent`, HTTP 429 retry backoff (`1.0s`, `2.0s`), `Retry-After` awareness, structured error hints, and defensive JSON schema parsing.
- `harness/main.py`: Implemented CLI argument parser (`-p`/`--prompt`, `--yes`) and top-level error boundary guaranteeing zero unhandled tracebacks.

## 5. Files Modified
- `harness/__init__.py` (created)
- `harness/utils/__init__.py` (created)
- `harness/utils/errors.py` (created)
- `harness/utils/logging.py` (created)
- `harness/config/__init__.py` (created)
- `harness/config/settings.py` (created)
- `harness/llm/__init__.py` (created)
- `harness/llm/models.py` (created)
- `harness/llm/client.py` (created)
- `harness/main.py` (created)
- `tests/unit/__init__.py` (created)
- `tests/unit/test_phase0_config_llm.py` (created)
- `docs/AUDIT_AND_ROADMAP.md` (updated progress table)
- `docs/prs/PR-01-phase-0-llm-client.md` (created)

## 6. Architectural Decisions
- **Adapter Boundary (`LLMClient` -> `LLMResponse`):** Application logic never touches raw `urllib` responses or provider JSON dicts directly. Adding a non-OpenAI provider later only requires implementing the same `chat(messages, tools) -> LLMResponse` interface.
- **OS Environment Precedence:** `load_dotenv()` checks `if key not in target` before inserting values so test harnesses (`tests/run.py`) and shell overrides are never overwritten by `.env`.
- **Stdout vs. Stderr Separation:** Model replies go exclusively to `stdout`; token counts, warnings, and errors go to `stderr`.

## 7. Tests Added or Modified
- Added `tests/unit/test_phase0_config_llm.py` (8 unit tests covering `.env` precedence, quote/comment parsing, missing/invalid config validation, secret redaction, HTTP 429 retry recovery, malformed JSON / empty choices handling, and CLI flag error handling).

## 8. Test Execution Results
- Contract tests (`python tests/run.py 0`): **8 passed, 0 failed**
- Unit tests (`python -m unittest -v tests/unit/test_phase0_config_llm.py`): **8 passed, 0 failed**

## 9. Security Considerations
- API keys are read strictly from environment variables / `.env` (never hardcoded).
- `redact_secrets()` strips both `Bearer <token>` patterns and registered secret values before printing any log or error text.
- URL scheme is restricted to `http://` and `https://`, blocking `file://` SSRF/local-file read abuse via `urllib.request.urlopen`!

## 10. Terminal Output
```text
Phase 0 - Talk to the LLM
  [PASS] sends a POST to <LLM_BASE_URL>/chat/completions
  [PASS] sends the API key as 'Authorization: Bearer <key>'
  [PASS] sends the model name from LLM_MODEL
  [PASS] sends the -p prompt as a user message
  [PASS] prints the model's reply and exits with code 0
  [PASS] handles a 401 (bad API key) with a friendly error
  [PASS] handles a 429 (rate limit): retry briefly or exit with a clear error
  [PASS] handles an unreachable server without crashing
============================================================
8 passed, 0 failed
```

## 11. Known Limitations
- Single-turn execution only in PR 01; tool calling (`read_file`) and iterative `agent_loop` arrive in PR 02 and PR 03.

## 12. Manual Testing Instructions
```bash
cp .env.example .env   # configure Groq, Gemini, OpenRouter, or local Ollama
python harness/main.py -p "Hello! Explain HTTP status 429 in one sentence."
python tests/run.py 0
python -m unittest -v tests/unit/test_phase0_config_llm.py
```
