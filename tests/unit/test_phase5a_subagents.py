"""Unit tests for Phase 5A: isolated subagents, recursion prevention, and permissions."""

import io
import json
import os
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from harness.agent.loop import agent_loop  # noqa: E402
from harness.agent.prompts import build_system_prompt  # noqa: E402
from harness.config.settings import Settings  # noqa: E402
from harness.llm.client import LLMClient  # noqa: E402
from harness.security.paths import WorkspacePaths  # noqa: E402
from harness.security.permissions import PermissionManager  # noqa: E402
from harness.tools.read_file import make_read_file_tool  # noqa: E402
from harness.tools.registry import ToolRegistry  # noqa: E402
from harness.tools.run_subagent import make_run_subagent_tool  # noqa: E402
from harness.tools.write_file import make_write_file_tool  # noqa: E402
from harness.utils.logging import HarnessLogger  # noqa: E402

TESTS_DIR = os.path.join(REPO_ROOT, "tests")
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)
from mock_server import MockLLM, text, tool_calls  # noqa: E402


class TestSubagentDelegation(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.workspace = self._tmp.name
        with open(os.path.join(self.workspace, "big.txt"), "w", encoding="utf-8") as f:
            f.write("BIG_INTERMEDIATE_DATA_999\n")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_subagent_isolates_intermediate_reads_and_blocks_recursion(self) -> None:
        server = MockLLM(
            [
                # 1. Parent delegates to subagent
                tool_calls(("run_subagent", {"task": "Inspect big.txt"}, "call_sub")),
                # 2. Subagent reads big.txt
                tool_calls(("read_file", {"path": "big.txt"}, "sub_read")),
                # 3. Subagent attempts recursive run_subagent (must fail gracefully!)
                tool_calls(("run_subagent", {"task": "nested"}, "sub_recurse")),
                # 4. Subagent returns concise summary
                text("Summary: found marker 999"),
                # 5. Parent finishes
                text("Parent final response"),
            ]
        ).start()
        try:
            logger = HarnessLogger(stream=io.StringIO(), quiet=True)
            settings = Settings(
                base_url=server.base_url,
                api_key="test-key",
                model="mock-model",
                workspace_root=self.workspace,
            )
            client = LLMClient(settings, logger=logger)
            paths = WorkspacePaths(self.workspace)
            perms = PermissionManager(
                auto_approve=False,
                line_reader=lambda: "n\n",
                prompt_stream=io.StringIO(),
            )
            reg = ToolRegistry()
            reg.register(make_read_file_tool(paths))
            reg.register(make_write_file_tool(paths, perms))
            reg.register(
                make_run_subagent_tool(
                    client=client,
                    parent_registry=reg,
                    system_prompt_builder=lambda child_r: build_system_prompt(
                        self.workspace, tool_names=child_r.names(), is_subagent=True
                    ),
                    logger=logger,
                )
            )

            parent_msgs = [
                {"role": "system", "content": "parent sys"},
                {"role": "user", "content": "PARENT_PRIVATE_CONTEXT"},
            ]
            final = agent_loop(parent_msgs, client, reg, logger=logger)
            self.assertEqual(final, "Parent final response")

            # Verify parent history does NOT contain BIG_INTERMEDIATE_DATA_999
            parent_serialized = json.dumps(parent_msgs)
            self.assertNotIn("BIG_INTERMEDIATE_DATA_999", parent_serialized)
            self.assertIn("Summary: found marker 999", parent_serialized)

            # Verify subagent's recursive call returned unknown-tool error
            sub_req_after_recurse = json.dumps(server.requests[3]["body"]["messages"])
            self.assertIn("unknown tool 'run_subagent'", sub_req_after_recurse)
        finally:
            server.stop()

    def test_subagent_cannot_bypass_parent_permission_gate(self) -> None:
        server = MockLLM(
            [
                tool_calls(("run_subagent", {"task": "Try writing"}, "call_sub")),
                tool_calls(("write_file", {"path": "sneaky.txt", "content": "x"}, "sub_w")),
                text("Write was denied"),
                text("Done"),
            ]
        ).start()
        try:
            logger = HarnessLogger(stream=io.StringIO(), quiet=True)
            settings = Settings(
                base_url=server.base_url,
                api_key="test-key",
                model="mock-model",
                workspace_root=self.workspace,
            )
            client = LLMClient(settings, logger=logger)
            paths = WorkspacePaths(self.workspace)
            perms = PermissionManager(
                auto_approve=False,
                line_reader=lambda: "n\n",
                prompt_stream=io.StringIO(),
            )
            reg = ToolRegistry()
            reg.register(make_write_file_tool(paths, perms))
            reg.register(
                make_run_subagent_tool(
                    client=client,
                    parent_registry=reg,
                    system_prompt_builder=lambda child_r: "sub sys",
                    logger=logger,
                )
            )
            msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "go"}]
            agent_loop(msgs, client, reg, logger=logger)
            self.assertFalse(os.path.exists(os.path.join(self.workspace, "sneaky.txt")))
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
