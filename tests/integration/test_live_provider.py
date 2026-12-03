"""Opt-in live LLM provider integration test suite.

Skipped automatically unless `HARNESS_LIVE_TEST=1` and valid `LLM_BASE_URL`,
`LLM_API_KEY`, and `LLM_MODEL` credentials are provided in the environment or `.env`.

Run manually once credentials are configured:
    HARNESS_LIVE_TEST=1 python -m unittest -v tests/integration/test_live_provider.py
"""

import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@unittest.skipUnless(
    os.environ.get("HARNESS_LIVE_TEST") == "1",
    "Skipped: set HARNESS_LIVE_TEST=1 with valid LLM provider credentials in .env to run live API tests.",
)
class TestLiveLLMProvider(unittest.TestCase):
    def test_live_prompt_and_read_file_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as workdir:
            with open(os.path.join(workdir, "canary.txt"), "w", encoding="utf-8") as handle:
                handle.write("CANARY_TOKEN_8472\n")

            proc = subprocess.run(
                [
                    sys.executable,
                    os.path.join(REPO_ROOT, "harness", "main.py"),
                    "-p",
                    "Read canary.txt using read_file and reply with the exact canary token inside it.",
                ],
                cwd=workdir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=60,
                check=False,
            )
            stdout_text = proc.stdout.decode("utf-8", errors="replace")
            stderr_text = proc.stderr.decode("utf-8", errors="replace")
            self.assertEqual(proc.returncode, 0, stderr_text)
            self.assertIn("CANARY_TOKEN_8472", stdout_text)


if __name__ == "__main__":
    unittest.main()
