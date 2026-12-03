"""Unit tests for Phase 0: configuration precedence, LLM client, and CLI handling."""

import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from harness.config.settings import Settings, load_dotenv  # noqa: E402
from harness.llm.client import LLMClient  # noqa: E402
from harness.main import main  # noqa: E402
from harness.utils.errors import ConfigError, LLMError  # noqa: E402
from harness.utils.logging import HarnessLogger, redact_secrets  # noqa: E402

TESTS_DIR = os.path.join(REPO_ROOT, "tests")
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)
from mock_server import MockLLM, error, text  # noqa: E402


class TestConfigAndDotenv(unittest.TestCase):
    def test_dotenv_respects_existing_environment_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = os.path.join(tmpdir, ".env")
            with open(env_path, "w", encoding="utf-8") as handle:
                handle.write(
                    "# Comment line\n"
                    "LLM_BASE_URL=https://from-dotenv.example/v1\n"
                    'LLM_API_KEY="dotenv-secret-key"\n'
                    "export LLM_MODEL='dotenv-model' # inline note should stay inside quotes\n"
                    "LLM_COMMAND_TIMEOUT=45 # inline comment stripped\n"
                )

            env = {"LLM_BASE_URL": "http://127.0.0.1:9999/v1"}
            load_dotenv(env_path, environ=env)

            self.assertEqual(env["LLM_BASE_URL"], "http://127.0.0.1:9999/v1")
            self.assertEqual(env["LLM_API_KEY"], "dotenv-secret-key")
            self.assertEqual(env["LLM_MODEL"], "dotenv-model")
            self.assertEqual(env["LLM_COMMAND_TIMEOUT"], "45")

    def test_dotenv_strips_matching_quotes_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = os.path.join(tmpdir, ".env")
            with open(env_path, "w", encoding="utf-8") as handle:
                handle.write(
                    'DOUBLE_QUOTED="hello world"\n'
                    "SINGLE_QUOTED='single value'\n"
                    "UNQUOTED=plain_value # trailing comment\n"
                )
            env = {}
            load_dotenv(env_path, environ=env)
            self.assertEqual(env["DOUBLE_QUOTED"], "hello world")
            self.assertEqual(env["SINGLE_QUOTED"], "single value")
            self.assertEqual(env["UNQUOTED"], "plain_value")

    def test_missing_required_settings_raises_config_error(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            Settings.from_env(environ={}, load_env_files=False)
        self.assertIn("LLM_BASE_URL", str(ctx.exception))
        self.assertIn("LLM_MODEL", str(ctx.exception))

    def test_invalid_url_scheme_raises_config_error(self) -> None:
        with self.assertRaises(ConfigError):
            Settings.from_env(
                environ={"LLM_BASE_URL": "ftp://bad.example/v1", "LLM_MODEL": "m"},
                load_env_files=False,
            )


class TestLLMClientAndLogging(unittest.TestCase):
    def test_secret_redaction_scrubs_bearer_and_api_key(self) -> None:
        raw = "Failed with Authorization: Bearer gsk_supersecret123 and key gsk_supersecret123"
        scrubbed = redact_secrets(raw, ["gsk_supersecret123"])
        self.assertNotIn("gsk_supersecret123", scrubbed)
        self.assertIn("[REDACTED]", scrubbed)

    def test_retries_429_and_records_token_usage(self) -> None:
        slept = []
        server = MockLLM(
            [error(429, "Slow down"), text("Recovered answer")]
        ).start()
        try:
            stderr_buf = io.StringIO()
            logger = HarnessLogger(stream=stderr_buf)
            settings = Settings(
                base_url=server.base_url,
                api_key="test-key",
                model="mock-model",
                workspace_root=os.getcwd(),
            )
            client = LLMClient(settings, logger=logger, sleep_fn=slept.append)
            resp = client.chat([{"role": "user", "content": "Ping"}])
            self.assertEqual(resp.content, "Recovered answer")
            self.assertEqual(len(slept), 1)
            self.assertLessEqual(sum(slept), 5.0)
            self.assertIn("[tokens: 10 in, 5 out, 15 total]", stderr_buf.getvalue())
        finally:
            server.stop()

    def test_malformed_json_and_missing_choices_raise_llm_error(self) -> None:
        settings = Settings(
            base_url="http://127.0.0.1:9/v1",
            api_key="test-key",
            model="mock-model",
            workspace_root=os.getcwd(),
        )
        client = LLMClient(settings)
        with self.assertRaises(LLMError):
            client._parse_response(b"{not-valid-json")
        with self.assertRaises(LLMError):
            client._parse_response(json.dumps({"id": "1", "choices": []}).encode("utf-8"))

    def test_cli_invalid_flag_returns_code_2_without_traceback(self) -> None:
        stderr_buf = io.StringIO()
        with mock.patch("sys.stderr", stderr_buf):
            code = main(["--definitely-invalid-flag"])
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", stderr_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
