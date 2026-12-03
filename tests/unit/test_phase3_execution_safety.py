"""Unit tests for Phase 3: write_file, run_command, permissions, timeouts, and safety."""

import io
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from harness.security.paths import WorkspacePaths  # noqa: E402
from harness.security.permissions import PermissionManager  # noqa: E402
from harness.tools.registry import ToolRegistry  # noqa: E402
from harness.tools.run_command import make_run_command_tool  # noqa: E402
from harness.tools.write_file import make_write_file_tool  # noqa: E402


class TestExecutionSafetyAndPermissions(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.workspace = self._tmp.name
        self.paths = WorkspacePaths(self.workspace)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _make_registry(self, answers=None, auto_approve: bool = False, timeout: float = 5.0) -> ToolRegistry:
        it = iter(answers or [])
        perms = PermissionManager(
            auto_approve=auto_approve,
            line_reader=lambda: next(it, None),
            prompt_stream=io.StringIO(),
        )
        reg = ToolRegistry()
        reg.register(make_write_file_tool(self.paths, perms))
        reg.register(make_run_command_tool(self.paths, perms, timeout_seconds=timeout))
        return reg

    def test_write_file_permission_accept_deny_and_eof(self) -> None:
        reg_deny = self._make_registry(answers=["n\n"])
        res_deny = reg_deny.execute(
            "write_file", json.dumps({"path": "a.txt", "content": "nope"})
        )
        self.assertIn("denied", res_deny.lower())
        self.assertFalse(os.path.exists(os.path.join(self.workspace, "a.txt")))

        reg_eof = self._make_registry(answers=[])  # immediate EOF
        res_eof = reg_eof.execute(
            "write_file", json.dumps({"path": "eof.txt", "content": "nope"})
        )
        self.assertIn("denied", res_eof.lower())

        reg_ok = self._make_registry(answers=["YES\n"])
        res_ok = reg_ok.execute(
            "write_file", json.dumps({"path": "nested/dir/ok.txt", "content": "hello\n"})
        )
        self.assertIn("Wrote", res_ok)
        with open(os.path.join(self.workspace, "nested/dir/ok.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "hello\n")

    def test_write_file_blocks_traversal_dotenv_and_git_hooks(self) -> None:
        reg = self._make_registry(auto_approve=True)

        trav = reg.execute(
            "write_file", json.dumps({"path": "../escape.txt", "content": "bad"})
        )
        self.assertIn("Error", trav)
        self.assertIn("outside", trav)

        env_res = reg.execute(
            "write_file", json.dumps({"path": ".env", "content": "LLM_API_KEY=hacked"})
        )
        self.assertIn("Error", env_res)

        git_hook = reg.execute(
            "write_file",
            json.dumps({"path": ".git/hooks/pre-commit", "content": "#!/bin/sh\nid"}),
        )
        self.assertIn("Error", git_hook)
        self.assertIn(".git", git_hook)

    def test_run_command_timeout_kills_child_tree_promptly(self) -> None:
        reg = self._make_registry(auto_approve=True, timeout=1.0)
        py = f'"{sys.executable}"'
        start = time.time()
        res = reg.execute(
            "run_command",
            json.dumps({"command": f"{py} -c \"import time; time.sleep(20)\""}),
        )
        elapsed = time.time() - start
        self.assertIn("timed out", res.lower())
        self.assertLess(elapsed, 8.0)

    def test_run_command_nonzero_exit_and_api_key_scrubbing(self) -> None:
        reg = self._make_registry(auto_approve=True, timeout=5.0)
        py = f'"{sys.executable}"'
        with mock.patch.dict(os.environ, {"LLM_API_KEY": "gsk_ultra_secret_value"}):
            res = reg.execute(
                "run_command",
                json.dumps(
                    {
                        "command": (
                            f"{py} -c \"import os, sys; "
                            "print('KEY=' + os.environ.get('LLM_API_KEY', 'NONE')); "
                            "sys.stderr.write('ERR_DETAIL'); sys.exit(7)\""
                        )
                    }
                ),
            )
        self.assertIn("exit code: 7", res)
        self.assertIn("KEY=NONE", res)
        self.assertNotIn("gsk_ultra_secret_value", res)
        self.assertIn("ERR_DETAIL", res)


if __name__ == "__main__":
    unittest.main()
