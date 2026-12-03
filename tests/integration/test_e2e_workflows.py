"""End-to-end integration tests exercising complete multi-tool coding workflows."""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from harness.main import main  # noqa: E402

TESTS_DIR = os.path.join(REPO_ROOT, "tests")
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)
from mock_server import MockLLM, text, tool_calls  # noqa: E402

FIXED_CALC_PY = '''"""A tiny calculator module (fixed)."""


def add(a, b):
    return a + b


def subtract(a, b):
    return a - b


def multiply(a, b):
    return a * b


def divide(a, b):
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b


def average(numbers):
    """Return the average of a list of numbers (0 for an empty list)."""
    if not numbers:
        return 0
    return sum(numbers) / len(numbers)
'''

FIXED_UTILS_PY = '''"""Small text helpers (fixed)."""


def word_count(text):
    """Count the words in a string."""
    return len(text.split())


def is_palindrome(word):
    """True if the word reads the same backwards (ignoring case)."""
    lowered = word.lower()
    return lowered == lowered[::-1]


def title_case(text):
    """Capitalise the first letter of every word."""
    return " ".join(w[:1].upper() + w[1:] for w in text.split())
'''


class TestEndToEndCodingWorkflows(unittest.TestCase):
    def test_diagnose_fix_and_verify_playground_project_end_to_end(self) -> None:
        """Simulates the full coding-assistant workflow on `examples/playground`:
        read files -> run failing tests -> write fixes -> re-run passing tests -> explain.
        """
        playground_src = os.path.join(REPO_ROOT, "examples", "playground")
        with tempfile.TemporaryDirectory() as workdir:
            for name in os.listdir(playground_src):
                shutil.copy2(os.path.join(playground_src, name), os.path.join(workdir, name))

            py = f'"{sys.executable}"'
            server = MockLLM(
                [
                    # Step 1: Read source and test files in parallel
                    tool_calls(
                        ("read_file", {"path": "calc.py"}, "r1"),
                        ("read_file", {"path": "test_calc.py"}, "r2"),
                        ("read_file", {"path": "utils.py"}, "r3"),
                        ("read_file", {"path": "test_utils.py"}, "r4"),
                    ),
                    # Step 2: Run initial test suite (expected to fail on deliberate bugs)
                    tool_calls(
                        ("run_command", {"command": f"{py} -m unittest -v"}, "run_fail"),
                    ),
                    # Step 3: Write fixes to calc.py and utils.py
                    tool_calls(
                        ("write_file", {"path": "calc.py", "content": FIXED_CALC_PY}, "w1"),
                        ("write_file", {"path": "utils.py", "content": FIXED_UTILS_PY}, "w2"),
                    ),
                    # Step 4: Re-run tests to verify all 12 tests now pass
                    tool_calls(
                        ("run_command", {"command": f"{py} -m unittest -v"}, "run_pass"),
                    ),
                    # Step 5: Deliver final engineering summary
                    text(
                        "Fixed 5 bugs across calc.py (subtract order, divide-by-zero ValueError, "
                        "empty average) and utils.py (whitespace split, case-insensitive palindrome). "
                        "All 12 unit tests now pass."
                    ),
                ]
            ).start()
            try:
                env = os.environ.copy()
                env.update(
                    {
                        "LLM_BASE_URL": server.base_url,
                        "LLM_API_KEY": "test-key",
                        "LLM_MODEL": "mock-model",
                        "PYTHONUTF8": "1",
                    }
                )
                # Approve all 4 risky tool calls interactively (`run_fail`, `w1`, `w2`, `run_pass`)
                proc = subprocess.run(
                    [
                        sys.executable,
                        os.path.join(REPO_ROOT, "harness", "main.py"),
                        "-p",
                        "Run the tests, find all bugs, fix them, and verify the tests pass.",
                    ],
                    cwd=workdir,
                    env=env,
                    input=b"y\ny\ny\ny\n",
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=30,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", errors="replace"))
                stdout_text = proc.stdout.decode("utf-8", errors="replace")
                self.assertIn("All 12 unit tests now pass.", stdout_text)

                # Verify Request #2 saw initial test failure (`FAILED`) and Request #5 saw `exit code: 0`
                req2_msgs = str(server.requests[2]["body"]["messages"])
                req4_msgs = str(server.requests[4]["body"]["messages"])
                self.assertIn("FAILED", req2_msgs)
                self.assertIn("exit code: 0", req4_msgs)
            finally:
                server.stop()

    def test_repl_session_combining_skills_subagent_tokens_and_compact(self) -> None:
        with tempfile.TemporaryDirectory() as workdir:
            os.makedirs(os.path.join(workdir, "skills", "ping"), exist_ok=True)
            with open(
                os.path.join(workdir, "skills", "ping", "SKILL.md"), "w", encoding="utf-8"
            ) as f:
                f.write("---\nname: ping\ndescription: Ping helper\n---\nPing target: $ARGUMENTS")
            with open(os.path.join(workdir, "AGENTS.md"), "w", encoding="utf-8") as f:
                f.write("Follow PEP 8.")

            server = MockLLM(
                [
                    tool_calls(("run_subagent", {"task": "Check status"}, "sub_1")),
                    text("Subagent reports healthy"),
                    text("Completed ping workflow"),
                    text("Compacted summary text"),
                ]
            ).start()
            try:
                old_cwd = os.getcwd()
                os.chdir(workdir)
                try:
                    env_patch = {
                        "LLM_BASE_URL": server.base_url,
                        "LLM_API_KEY": "test-key",
                        "LLM_MODEL": "mock-model",
                    }
                    stdin_data = io.StringIO("/ping server-1\n/tokens\n/compact\n/exit\n")
                    stdout_buf = io.StringIO()
                    stderr_buf = io.StringIO()
                    with mock.patch.dict(os.environ, env_patch, clear=False), mock.patch(
                        "sys.stdin", stdin_data
                    ), mock.patch("sys.stdout", stdout_buf), mock.patch(
                        "sys.stderr", stderr_buf
                    ):
                        rc = main([])
                finally:
                    os.chdir(old_cwd)

                self.assertEqual(rc, 0)
                output = stdout_buf.getvalue()
                self.assertIn("Completed ping workflow", output)
                self.assertIn("Context estimate:", output)
                self.assertIn("Compacted conversation:", output)
            finally:
                server.stop()


if __name__ == "__main__":
    unittest.main()
