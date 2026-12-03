---
name: write-tests
description: Design and write comprehensive unit tests for a target source file, execute them, and report pass/fail results.
---
# Write Unit Tests

Write thorough unit tests for: `$ARGUMENTS`

Follow this workflow:

1. **Inspect target code:** Read the target file with `read_file` and catalog every public function, class, and error branch.
2. **Plan test matrix:** Cover:
   - Happy-path behavior with representative inputs.
   - Boundary & edge cases (empty inputs, zero, whitespace, Unicode, large inputs).
   - Error & security cases (invalid arguments, missing files, exceptions).
3. **Zero extra dependencies:** Use Python's built-in `unittest` module (`unittest.TestCase` and `unittest.mock`) unless the project's `AGENTS.md` specifies otherwise.
4. **Write test file:** Save tests with `write_file` (for example `test_<module>.py` or under `tests/`).
5. **Execute & verify:** Run the test suite with `run_command` (`python -m unittest -v <test_file>`) and report exact results. If a test uncovers a real bug in production code, report the root cause clearly before modifying production logic unless asked to fix it too.
