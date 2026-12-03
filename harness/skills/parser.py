"""Frontmatter parser and `$ARGUMENTS` template renderer for SKILL.md files."""

from typing import Dict, Sequence, Tuple


def _strip_matching_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def parse_frontmatter(raw_text: str) -> Tuple[Dict[str, str], str]:
    """Split a `SKILL.md` document into `(metadata_dict, markdown_body)`.

    Handles:
    - Standard `--- ... ---` frontmatter blocks.
    - Windows CRLF (`\\r\\n`) line endings.
    - Additional `---` horizontal rules inside the Markdown body without splitting them.
    - Missing or unclosed frontmatter blocks (gracefully treated as body-only).
    """
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.startswith("---\n") and normalized.strip() != "---":
        return {}, normalized.strip()

    lines = normalized.split("\n")
    closing_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            closing_idx = idx
            break

    if closing_idx is None:
        # Malformed/unclosed frontmatter: fall back safely rather than crashing.
        return {}, normalized.strip()

    header: Dict[str, str] = {}
    for line in lines[1:closing_idx]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, raw_val = stripped.split(":", 1)
        clean_key = key.strip()
        if clean_key:
            header[clean_key] = _strip_matching_quotes(raw_val.strip())

    body = "\n".join(lines[closing_idx + 1 :]).strip()
    return header, body


def render_skill_instructions(
    folder_rel: str,
    instructions: str,
    arguments: str = "",
    supporting_files: Sequence[str] = (),
) -> str:
    """Format a loaded skill's instructions for injection into the conversation."""
    clean_folder = folder_rel.replace("\\", "/")
    clean_args = arguments.strip()
    body = instructions

    if "$ARGUMENTS" in body:
        body = body.replace("$ARGUMENTS", clean_args)
    elif clean_args:
        body = f"{body}\n\nARGUMENTS: {clean_args}"

    header_lines = [f"Skill folder: {clean_folder}"]
    if supporting_files:
        formatted_files = ", ".join(f.replace("\\", "/") for f in supporting_files)
        header_lines.append(f"Supporting resources: {formatted_files}")

    return "\n".join(header_lines) + "\n\n" + body
