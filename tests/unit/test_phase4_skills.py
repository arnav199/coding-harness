"""Unit tests for Phase 4: SKILL.md parsing, progressive disclosure, /skill, and use_skill."""

import json
import os
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from harness.agent.prompts import build_system_prompt  # noqa: E402
from harness.security.paths import WorkspacePaths  # noqa: E402
from harness.skills.loader import discover_skills  # noqa: E402
from harness.skills.parser import parse_frontmatter, render_skill_instructions  # noqa: E402
from harness.tools.registry import ToolRegistry  # noqa: E402
from harness.tools.use_skill import make_use_skill_tool  # noqa: E402


class TestSkillsSystem(unittest.TestCase):
    def test_frontmatter_handles_crlf_inner_rules_and_malformed_headers(self) -> None:
        doc = (
            "---\r\n"
            "name: demo-skill\r\n"
            'description: "Demo description"\r\n'
            "---\r\n"
            "# Heading\r\n"
            "---\r\n"
            "Body after inner rule for $ARGUMENTS.\r\n"
        )
        meta, body = parse_frontmatter(doc)
        self.assertEqual(meta["name"], "demo-skill")
        self.assertEqual(meta["description"], "Demo description")
        self.assertIn("---\nBody after inner rule", body)

        # Unclosed frontmatter does not crash
        meta_bad, body_bad = parse_frontmatter("---\nname: broken\nno closing fence")
        self.assertEqual(meta_bad, {})
        self.assertIn("name: broken", body_bad)

    def test_render_skill_replaces_or_appends_arguments(self) -> None:
        replaced = render_skill_instructions(
            "skills\\explain", "Explain $ARGUMENTS now.", "calc.py"
        )
        self.assertIn("Skill folder: skills/explain", replaced)
        self.assertIn("Explain calc.py now.", replaced)
        self.assertNotIn("$ARGUMENTS", replaced)

        appended = render_skill_instructions(
            "skills/shout", "Repeat in uppercase.", "hello world"
        )
        self.assertIn("ARGUMENTS: hello world", appended)

    def test_discover_skills_supporting_files_and_use_skill_tool(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = os.path.join(tmpdir, "skills", "custom")
            scripts_dir = os.path.join(skill_dir, "scripts")
            os.makedirs(scripts_dir, exist_ok=True)
            with open(os.path.join(skill_dir, "SKILL.md"), "w", encoding="utf-8") as f:
                f.write(
                    "---\nname: custom\ndescription: Custom helper\n---\nRun script on $ARGUMENTS."
                )
            with open(os.path.join(scripts_dir, "helper.py"), "w", encoding="utf-8") as f:
                f.write("print('ok')\n")

            # Malformed empty SKILL.md is skipped gracefully
            empty_dir = os.path.join(tmpdir, "skills", "empty")
            os.makedirs(empty_dir, exist_ok=True)
            with open(os.path.join(empty_dir, "SKILL.md"), "w", encoding="utf-8") as f:
                f.write("")

            paths = WorkspacePaths(tmpdir)
            skills = discover_skills(paths)
            self.assertIn("custom", skills)
            self.assertNotIn("empty", skills)
            self.assertIn("skills/custom/scripts/helper.py", skills["custom"].supporting_files)

            # Progressive disclosure check: system prompt lists description, NOT body
            sys_prompt = build_system_prompt(tmpdir, skills=skills)
            self.assertIn("custom: Custom helper", sys_prompt)
            self.assertNotIn("Run script on", sys_prompt)

            reg = ToolRegistry()
            reg.register(make_use_skill_tool(skills))
            loaded = reg.execute(
                "use_skill", json.dumps({"name": "custom", "arguments": "target.py"})
            )
            self.assertIn("Skill folder: skills/custom", loaded)
            self.assertIn("Run script on target.py.", loaded)

            missing = reg.execute("use_skill", json.dumps({"name": "nonexistent"}))
            self.assertIn("Error: unknown skill", missing)
            self.assertIn("custom", missing)

    def test_repository_bundled_skills_exist_and_parse(self) -> None:
        repo_paths = WorkspacePaths(REPO_ROOT)
        repo_skills = discover_skills(repo_paths)
        for required_skill in ("explain-code", "write-tests", "project-stats"):
            self.assertIn(required_skill, repo_skills)
            self.assertTrue(repo_skills[required_skill].description)
            self.assertTrue(repo_skills[required_skill].instructions)


if __name__ == "__main__":
    unittest.main()
