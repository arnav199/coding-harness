"""Unit tests for Phase 2: iterative agent_loop, system prompt, REPL, and slash commands."""

import io
import os
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from harness.agent.loop import agent_loop  # noqa: E402
from harness.agent.prompts import build_system_prompt  # noqa: E402
from harness.config.settings import Settings  # noqa: E402
from harness.llm.client import LLMClient  # noqa: E402
from harness.main import handle_input_line, run_repl  # noqa: E402
from harness.security.paths import WorkspacePaths  # noqa: E402
from harness.tools.read_file import make_read_file_tool  # noqa: E402
from harness.tools.registry import ToolRegistry  # noqa: E402
from harness.utils.logging import HarnessLogger  # noqa: E402

TESTS_DIR = os.path.join(REPO_ROOT, "tests")
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)
from mock_server import MockLLM, text, tool_calls  # noqa: E402


class TestAgentLoopAndREPL(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.workspace = self._tmp.name
        with open(os.path.join(self.workspace, "f1.txt"), "w", encoding="utf-8") as f:
            f.write("ONE")
        with open(os.path.join(self.workspace, "f2.txt"), "w", encoding="utf-8") as f:
            f.write("TWO")

        self.registry = ToolRegistry()
        self.registry.register(make_read_file_tool(WorkspacePaths(self.workspace)))
        self.logger = HarnessLogger(stream=io.StringIO(), quiet=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _client_for(self, server: MockLLM) -> LLMClient:
        settings = Settings(
            base_url=server.base_url,
            api_key="test-key",
            model="mock-model",
            workspace_root=self.workspace,
        )
        return LLMClient(settings, logger=self.logger)

    def test_system_prompt_contains_workspace_and_os(self) -> None:
        prompt = build_system_prompt(self.workspace, tool_names=["read_file"])
        self.assertIn(self.workspace, prompt)
        self.assertIn("Operating system:", prompt)

    def test_sequential_and_parallel_tool_calls(self) -> None:
        server = MockLLM(
            [
                tool_calls(
                    ("read_file", {"path": "f1.txt"}, "c1"),
                    ("read_file", {"path": "f2.txt"}, "c2"),
                ),
                text("Combined: ONE and TWO"),
            ]
        ).start()
        try:
            client = self._client_for(server)
            messages = [
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "read both"},
            ]
            answer = agent_loop(messages, client, self.registry, self.logger, max_steps=5)
            self.assertEqual(answer, "Combined: ONE and TWO")
            tool_msgs = [m for m in messages if m["role"] == "tool"]
            self.assertEqual(len(tool_msgs), 2)
            self.assertEqual(tool_msgs[0]["content"], "ONE")
            self.assertEqual(tool_msgs[1]["content"], "TWO")
        finally:
            server.stop()

    def test_step_limit_terminates_cleanly_with_paired_tool_messages(self) -> None:
        server = MockLLM(
            [tool_calls(("read_file", {"path": "f1.txt"}, "loop_id"))],
            repeat_last=True,
        ).start()
        try:
            client = self._client_for(server)
            messages = [
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "loop"},
            ]
            result = agent_loop(messages, client, self.registry, self.logger, max_steps=3)
            self.assertIn("step limit", result)
            self.assertEqual(len(server.requests), 3)
            # Last message in history must be the `tool` result, not an unanswered tool_call.
            self.assertEqual(messages[-1]["role"], "tool")
        finally:
            server.stop()

    def test_slash_commands_and_repl_eof(self) -> None:
        server = MockLLM([text("First reply"), text("After clear")]).start()
        try:
            client = self._client_for(server)
            messages = [{"role": "system", "content": "sys"}]
            inputs = iter(
                [
                    "hello\n",
                    "/help\n",
                    "/unknowncmd\n",
                    "/clear\n",
                    "second\n",
                    None,  # EOF
                ]
            )
            stdout_buf = io.StringIO()
            with mock.patch("sys.stdout", stdout_buf):
                rc = run_repl(
                    messages=messages,
                    client=client,
                    registry=self.registry,
                    logger=self.logger,
                    max_steps=5,
                    line_reader=lambda: next(inputs),
                )
            self.assertEqual(rc, 0)
            out = stdout_buf.getvalue()
            self.assertIn("First reply", out)
            self.assertIn("/clear", out)
            self.assertIn("Unknown command: /unknowncmd", out)
            self.assertIn("Conversation cleared.", out)
            self.assertIn("After clear", out)
            # Request #2 must not contain "hello" because /clear wiped prior turns.
            req2_text = str(server.requests[1]["body"]["messages"])
            self.assertNotIn("hello", req2_text)
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
