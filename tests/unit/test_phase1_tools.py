"""Unit tests for Phase 1: workspace path security, ToolRegistry, and read_file."""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from harness.security.paths import WorkspacePaths  # noqa: E402
from harness.tools.read_file import make_read_file_tool  # noqa: E402
from harness.tools.registry import ToolRegistry  # noqa: E402
from harness.utils.errors import SecurityError  # noqa: E402


class TestWorkspacePathsAndReadFile(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.workspace = self._tmp.name
        self.paths = WorkspacePaths(self.workspace)
        self.registry = ToolRegistry()
        self.registry.register(make_read_file_tool(self.paths))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write_raw(self, rel: str, data: bytes) -> str:
        full = os.path.join(self.workspace, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as handle:
            handle.write(data)
        return full

    def test_reads_valid_workspace_file(self) -> None:
        self._write_raw("src/hello.py", b"print('hi')\n")
        out = self.registry.execute("read_file", json.dumps({"path": "src/hello.py"}))
        self.assertEqual(out, "print('hi')\n")

    def test_handles_missing_file_and_directory_gracefully(self) -> None:
        os.makedirs(os.path.join(self.workspace, "subdir"), exist_ok=True)
        missing = self.registry.execute("read_file", json.dumps({"path": "nope.txt"}))
        self.assertIn("Error", missing)
        self.assertIn("not found", missing)

        dir_res = self.registry.execute("read_file", json.dumps({"path": "subdir"}))
        self.assertIn("Error", dir_res)
        self.assertIn("directory", dir_res)

    def test_blocks_path_traversal_and_null_bytes(self) -> None:
        traversal = self.registry.execute(
            "read_file", json.dumps({"path": "../../outside.txt"})
        )
        self.assertIn("Error", traversal)
        self.assertIn("outside the active workspace", traversal)

        with self.assertRaises(SecurityError):
            self.paths.resolve_path("bad\x00file.txt")

    def test_blocks_symlink_escape_outside_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as outside_dir:
            outside_secret = os.path.join(outside_dir, "outside.txt")
            with open(outside_secret, "w", encoding="utf-8") as handle:
                handle.write("OUTSIDE-SECRET")

            link_path = os.path.join(self.workspace, "escape_link.txt")
            created_real_symlink = False
            try:
                os.symlink(outside_secret, link_path)
                created_real_symlink = True
            except OSError:
                # On Windows without Developer Mode, verify via realpath resolution too.
                pass

            if created_real_symlink:
                res = self.registry.execute(
                    "read_file", json.dumps({"path": "escape_link.txt"})
                )
                self.assertIn("Error", res)
                self.assertIn("outside the active workspace", res)
            else:
                orig_realpath = os.path.realpath

                def fake_realpath(p: str) -> str:
                    if p.endswith("escape_link.txt"):
                        return orig_realpath(outside_secret)
                    return orig_realpath(p)

                with mock.patch("os.path.realpath", side_effect=fake_realpath):
                    res = self.registry.execute(
                        "read_file", json.dumps({"path": "escape_link.txt"})
                    )
                    self.assertIn("Error", res)
                    self.assertIn("outside the active workspace", res)

    def test_blocks_dotenv_secrets_but_allows_dotenv_example(self) -> None:
        self._write_raw(".env", b"LLM_API_KEY=super_secret\n")
        self._write_raw(".env.local", b"LLM_API_KEY=local_secret\n")
        self._write_raw(".env.example", b"LLM_API_KEY=your_key_here\n")

        blocked_env = self.registry.execute("read_file", json.dumps({"path": ".env"}))
        self.assertIn("Error", blocked_env)
        self.assertNotIn("super_secret", blocked_env)

        blocked_local = self.registry.execute(
            "read_file", json.dumps({"path": ".env.local"})
        )
        self.assertIn("Error", blocked_local)

        allowed_example = self.registry.execute(
            "read_file", json.dumps({"path": ".env.example"})
        )
        self.assertIn("your_key_here", allowed_example)

    def test_rejects_binary_files_and_invalid_tool_arguments(self) -> None:
        self._write_raw("image.bin", b"\x89PNG\r\n\x1a\n\x00\x00\x00")
        bin_res = self.registry.execute("read_file", json.dumps({"path": "image.bin"}))
        self.assertIn("Error", bin_res)
        self.assertIn("binary", bin_res)

        bad_json = self.registry.execute("read_file", "{broken")
        self.assertIn("Error: invalid JSON", bad_json)

        missing_arg = self.registry.execute("read_file", "{}")
        self.assertIn("Missing required argument 'path'", missing_arg)

        wrong_type = self.registry.execute("read_file", json.dumps({"path": 123}))
        self.assertIn("Invalid type for argument 'path'", wrong_type)

        unknown = self.registry.execute("nonexistent_tool", "{}")
        self.assertIn("unknown tool", unknown)


if __name__ == "__main__":
    unittest.main()
