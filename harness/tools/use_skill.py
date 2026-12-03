"""Implementation of the `use_skill` tool for progressive disclosure."""

from typing import Any, Dict, Mapping

from harness.skills.loader import Skill
from harness.tools.registry import ToolDefinition


def make_use_skill_tool(skills: Mapping[str, Skill]) -> ToolDefinition:
    """Create the `use_skill` tool allowing the model to load full SKILL.md instructions."""

    def _use_skill_handler(args: Dict[str, Any]) -> str:
        raw_name: str = args["name"].strip()
        if raw_name.startswith("/"):
            raw_name = raw_name[1:]
        skill_args: str = str(args.get("arguments") or "")

        skill = skills.get(raw_name)
        if skill is None:
            available = ", ".join(sorted(skills.keys())) if skills else "none"
            return (
                f"Error: unknown skill '{raw_name}'. "
                f"Available skills: {available}."
            )

        return skill.render(skill_args)

    return ToolDefinition(
        name="use_skill",
        description=(
            "Load the full instructions and folder path for a named skill listed "
            "in the system prompt."
        ),
        parameters={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Name of the skill to load (for example 'project-stats').",
                },
                "arguments": {
                    "type": "string",
                    "description": "Optional arguments to substitute into $ARGUMENTS.",
                },
            },
            "required": ["name"],
        },
        handler=_use_skill_handler,
        requires_permission=False,
    )
