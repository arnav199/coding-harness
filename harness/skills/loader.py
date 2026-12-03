"""Workspace skill discovery (`skills/*/SKILL.md`) with security boundary checks."""

from dataclasses import dataclass
import os
from typing import Dict, List, Optional, Tuple

from harness.security.paths import WorkspacePaths
from harness.skills.parser import parse_frontmatter, render_skill_instructions
from harness.utils.errors import SecurityError
from harness.utils.logging import HarnessLogger

MAX_SKILL_FILE_BYTES = 128 * 1024
MAX_SUPPORTING_FILES = 20
_RESOURCE_SUBDIRS = ("scripts", "references", "resources")


@dataclass(frozen=True)
class Skill:
    """Metadata and lazy-loaded body for a discovered skill."""

    name: str
    description: str
    instructions: str
    folder: str
    supporting_files: Tuple[str, ...] = ()

    def render(self, arguments: str = "") -> str:
        return render_skill_instructions(
            folder_rel=self.folder,
            instructions=self.instructions,
            arguments=arguments,
            supporting_files=self.supporting_files,
        )


def _discover_supporting_files(
    paths: WorkspacePaths,
    skill_dir: str,
) -> Tuple[str, ...]:
    """Find optional scripts/references bundled inside a skill folder."""
    discovered: List[str] = []
    for sub in _RESOURCE_SUBDIRS:
        sub_path = os.path.join(skill_dir, sub)
        if not os.path.isdir(sub_path):
            continue
        for root, dirs, files in os.walk(sub_path):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
            for fname in sorted(files):
                if fname.startswith(".") or fname.endswith(".pyc"):
                    continue
                candidate = os.path.join(root, fname)
                try:
                    resolved = paths.resolve_path(candidate, for_write=False)
                except SecurityError:
                    continue
                discovered.append(paths.relpath(resolved))
                if len(discovered) >= MAX_SUPPORTING_FILES:
                    return tuple(discovered)
    return tuple(discovered)


def discover_skills(
    paths: WorkspacePaths,
    logger: Optional[HarnessLogger] = None,
) -> Dict[str, Skill]:
    """Scan `<workspace>/skills/*/SKILL.md` and return discovered skills keyed by name."""
    skills: Dict[str, Skill] = {}
    skills_root = os.path.join(paths.root, "skills")
    if not os.path.isdir(skills_root):
        return skills

    try:
        entries = sorted(os.listdir(skills_root))
    except OSError as exc:
        if logger:
            logger.warn(f"Could not read skills directory: {exc}")
        return skills

    for entry in entries:
        if entry.startswith("."):
            continue
        folder_candidate = os.path.join(skills_root, entry)
        skill_md_candidate = os.path.join(folder_candidate, "SKILL.md")
        if not os.path.exists(skill_md_candidate):
            continue

        try:
            resolved_md = paths.resolve_path(skill_md_candidate, for_write=False)
            resolved_folder = paths.resolve_path(folder_candidate, for_write=False)
        except SecurityError as exc:
            if logger:
                logger.warn(f"Skipping unsafe skill '{entry}': {exc}")
            continue

        if not os.path.isfile(resolved_md):
            continue

        try:
            with open(resolved_md, "rb") as handle:
                raw_bytes = handle.read(MAX_SKILL_FILE_BYTES + 1)
            if len(raw_bytes) > MAX_SKILL_FILE_BYTES or b"\x00" in raw_bytes[:4096]:
                if logger:
                    logger.warn(f"Skipping oversized or binary skill file in '{entry}'.")
                continue
            raw_text = raw_bytes.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            if logger:
                logger.warn(f"Skipping unreadable SKILL.md in '{entry}': {exc}")
            continue

        header, body = parse_frontmatter(raw_text)
        if not body and not header:
            if logger:
                logger.warn(f"Skipping empty SKILL.md in '{entry}'.")
            continue

        name = (header.get("name") or entry).strip()
        if not name or " " in name or "/" in name or "\\" in name:
            name = entry
        description = (
            header.get("description") or f"Instructions from skills/{entry}/SKILL.md."
        ).strip()

        rel_folder = paths.relpath(resolved_folder)
        supporting = _discover_supporting_files(paths, resolved_folder)

        skills[name] = Skill(
            name=name,
            description=description,
            instructions=body,
            folder=rel_folder,
            supporting_files=supporting,
        )

    return skills
