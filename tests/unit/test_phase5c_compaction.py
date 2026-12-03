"""Unit tests for Phase 5C: token estimation, turn-safe compaction, and fallback resilience."""

import io
import json
import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from harness.agent.context import ContextManager, group_into_turns  # noqa: E402
from harness.config.settings import Settings  # noqa: E402
from harness.llm.client import LLMClient  # noqa: E402
from harness.utils.logging import HarnessLogger  # noqa: E402

TESTS_DIR = os.path.join(REPO_ROOT, "tests")
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)
from mock_server import MockLLM, error, text  # noqa: E402


class TestContextCompaction(unittest.TestCase):
    def test_never_separates_assistant_tool_calls_from_tool_results(self) -> None:
        msgs = [
            {"role": "user", "content": "turn 1 " + ("x" * 1200)},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "read_file", "arguments": '{"path":"a.py"}'},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "call_1", "content": "file body " + ("y" * 1200)},
            {"role": "assistant", "content": "done turn 1"},
            {"role": "user", "content": "turn 2 recent"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_2",
                        "type": "function",
                        "function": {"name": "read_file", "arguments": '{"path":"b.py"}'},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "call_2", "content": "file b"},
            {"role": "assistant", "content": "done turn 2"},
            {"role": "user", "content": "newest user question"},
        ]
        groups = group_into_turns(msgs)
        self.assertEqual(len(groups), 3)

        server = MockLLM([text("Summary: inspected a.py in turn 1.")]).start()
        try:
            logger = HarnessLogger(stream=io.StringIO(), quiet=True)
            settings = Settings(
                base_url=server.base_url,
                api_key="k",
                model="m",
                workspace_root=os.getcwd(),
                context_limit=600,
            )
            client = LLMClient(settings, logger=logger)
            mgr = ContextManager(context_limit=600, client=client, logger=logger)

            full_history = [{"role": "system", "content": "SYSTEM_CORE"}] + msgs
            did_compact, before, after = mgr.maybe_compact(full_history)
            self.assertTrue(did_compact)
            self.assertLess(after, before)
            self.assertEqual(full_history[0]["content"], "SYSTEM_CORE")
            self.assertEqual(full_history[-1]["content"], "newest user question")

            # Check every remaining tool message still immediately follows its assistant tool_calls
            for idx, m in enumerate(full_history):
                if m.get("role") == "tool":
                    prev = full_history[idx - 1]
                    self.assertIn(prev.get("role"), ("assistant", "tool"))
        finally:
            server.stop()

    def test_compaction_falls_back_gracefully_when_llm_summary_fails(self) -> None:
        server = MockLLM([error(500, "Provider outage")]).start()
        try:
            logger = HarnessLogger(stream=io.StringIO(), quiet=True)
            settings = Settings(
                base_url=server.base_url,
                api_key="k",
                model="m",
                workspace_root=os.getcwd(),
                context_limit=300,
            )
            client = LLMClient(settings, logger=logger)
            mgr = ContextManager(context_limit=300, client=client, logger=logger)

            history = [
                {"role": "system", "content": "SYSTEM_CORE"},
                {"role": "user", "content": "Modify calc.py " + ("a" * 1500)},
                {"role": "assistant", "content": "Updated calc.py"},
                {"role": "user", "content": "Now run tests"},
            ]
            did_compact, _, _ = mgr.maybe_compact(history)
            self.assertTrue(did_compact)
            serialized = json.dumps(history)
            self.assertIn("Modify calc.py", serialized)
            self.assertEqual(history[-1]["content"], "Now run tests")
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
