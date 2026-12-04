"""Validate the course's SKILL.md files and their local Markdown links."""

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

import yaml


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    body: str
    text: str


def load_skill(folder: Path) -> Skill:
    entrypoint = folder / "SKILL.md"
    if entrypoint.is_symlink() or not entrypoint.is_file():
        raise ValueError(f"Expected a regular SKILL.md file in {folder}")
    if entrypoint.stat().st_size > 64 * 1024:
        raise ValueError(f"SKILL.md exceeds 64 KiB in {folder}")
    text = entrypoint.read_text(encoding="utf-8")

    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip() != "---":
        raise ValueError(f"Missing YAML frontmatter in {folder}")
    end = next((index for index, line in enumerate(lines[1:], 1) if line.rstrip() == "---"), None)
    if end is None:
        raise ValueError(f"Unterminated YAML frontmatter in {folder}")
    try:
        metadata = yaml.safe_load("".join(lines[1:end]))
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML frontmatter in {folder}") from exc
    if not isinstance(metadata, dict):
        raise ValueError(f"Frontmatter must be a mapping in {folder}")

    name = metadata.get("name")
    if not isinstance(name, str) or len(name) > 64 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValueError(f"Invalid skill name in {folder}")
    if name != folder.name:
        raise ValueError(f"Skill name must match directory name in {folder}")
    description = metadata.get("description")
    if not isinstance(description, str) or not description.strip() or len(description) > 1024:
        raise ValueError(f"Expected a skill description of 1–1024 characters in {folder}")
    body = "".join(lines[end + 1:]).strip()
    if not body:
        raise ValueError(f"Expected Markdown instructions in {folder}")

    # These examples use inline Markdown links. Check local file targets.
    for target in re.findall(r"\]\(([^)\s]+)\)", body):
        link = urlsplit(target)
        if link.scheme in ("http", "https") or target.startswith("#"):
            continue
        relative = unquote(link.path)
        path = PurePosixPath(relative)
        resolved = (folder / relative).resolve()
        if (
            link.scheme or link.netloc or path.is_absolute() or ".." in path.parts
            or "\\" in relative or not resolved.is_relative_to(folder.resolve()) or not resolved.is_file()
        ):
            raise ValueError(f"Invalid supporting file reference {target!r} in {folder}")
    return Skill(name, description, body, text)
