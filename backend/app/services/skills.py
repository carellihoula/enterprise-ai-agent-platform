"""Agent skills: SKILL.md parsing, the skills catalog of the system prompt, and the tools that
load a skill on demand.

Progressive disclosure keeps prompts small: the system prompt only lists each attached skill's
name and description; the agent calls ``load_skill`` to read the full instructions of the skill
that matches the request, and ``read_skill_resource`` for one of its files.
"""

import json
import re
from dataclasses import dataclass, field

import yaml
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, selectinload

from app.engine.tool_metadata import READ_ONLY
from app.models.entities import Agent
from app.models.skill_schemas import (
    MAX_DESCRIPTION_CHARS,
    MAX_INSTRUCTIONS_CHARS,
    MAX_NAME_CHARS,
    SKILL_NAME_PATTERN,
    one_line,
)
from app.models.skills import AgentSkill, Skill

LOAD_SKILL_TOOL = "load_skill"
READ_RESOURCE_TOOL = "read_skill_resource"
_FRONTMATTER = re.compile(r"^﻿?---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)


class SkillParseError(ValueError):
    """Raised when a SKILL.md file cannot be turned into a skill."""


@dataclass(frozen=True)
class ParsedSkill:
    """Skill fields read from a SKILL.md file.

    Attributes:
        name (str): Slug from the frontmatter.
        description (str): Description from the frontmatter.
        instructions (str): Markdown body.
    """

    name: str
    description: str
    instructions: str


@dataclass
class LoadedSkill:
    """In-memory copy of an agent's skill for one chat request.

    Attributes:
        name (str): Slug.
        description (str): When the skill applies.
        instructions (str): Full instructions.
        resources (dict[str, str]): File contents by file name.
    """

    name: str
    description: str
    instructions: str
    resources: dict[str, str] = field(default_factory=dict)


def _frontmatter_text(meta: dict[str, object], key: str) -> str:
    """Reads a required text field of the frontmatter.

    Args:
        meta (dict[str, object]): Parsed frontmatter.
        key (str): Field name.

    Returns:
        str: The stripped value.

    Raises:
        SkillParseError: If the field is missing, empty or not text.
    """
    value = meta.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SkillParseError(f"The frontmatter must have a '{key}' field with text.")
    return value.strip()


def parse_skill_markdown(text: str) -> ParsedSkill:
    """Reads a SKILL.md file strictly: a YAML frontmatter with ``name`` and ``description``,
    then the Markdown instructions.

    Nothing is guessed or corrected: a missing field, an invalid name or a too long
    description is refused with a message saying what to fix.

    Args:
        text (str): File content.

    Returns:
        ParsedSkill: Name, description and instructions.

    Raises:
        SkillParseError: If the frontmatter is missing or invalid, a required field is missing,
            the name does not follow the format, a limit is exceeded, or the body is empty.
    """
    match = _FRONTMATTER.match(text)
    if match is None:
        raise SkillParseError(
            "The file must start with a frontmatter: a '---' line, 'name: my-skill' and "
            "'description: ...', then a closing '---' line."
        )
    try:
        meta = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        raise SkillParseError(f"The frontmatter is not valid YAML: {exc}") from exc
    if not isinstance(meta, dict):
        raise SkillParseError("The frontmatter must be a list of 'key: value' lines.")

    name = _frontmatter_text(meta, "name")
    if len(name) > MAX_NAME_CHARS or not re.fullmatch(SKILL_NAME_PATTERN, name):
        raise SkillParseError(
            f"Invalid name '{name[:80]}': use lowercase letters, digits and single hyphens, "
            f"at most {MAX_NAME_CHARS} characters (e.g. meeting-minutes)."
        )
    # [One Line] Multi-line YAML values (">", "|", indented lines) become a single line
    description = one_line(_frontmatter_text(meta, "description"))
    if len(description) > MAX_DESCRIPTION_CHARS:
        raise SkillParseError(
            f"The description has {len(description)} characters; the limit is "
            f"{MAX_DESCRIPTION_CHARS}."
        )
    instructions = text[match.end() :].strip()
    if not instructions:
        raise SkillParseError("The file has no instructions after the frontmatter.")
    if len(instructions) > MAX_INSTRUCTIONS_CHARS:
        raise SkillParseError(
            f"The instructions have {len(instructions)} characters; the limit is "
            f"{MAX_INSTRUCTIONS_CHARS}."
        )
    return ParsedSkill(name=name, description=description, instructions=instructions)


def sync_agent_skills(
    db: Session, agent_id: str, workspace_id: str, skill_ids: list[str]
) -> list[str]:
    """Replaces the skills of an agent, keeping only skills of its workspace.

    Args:
        db (Session): Database session.
        agent_id (str): Agent UUID.
        workspace_id (str): Workspace UUID; skills of other workspaces are ignored.
        skill_ids (list[str]): Wanted skill UUIDs.

    Returns:
        list[str]: Skill UUIDs actually attached.
    """
    unique_ids = list(dict.fromkeys(sid.strip() for sid in skill_ids if sid.strip()))
    valid_ids: list[str] = []
    if unique_ids:
        # [Tenant Isolation] A forged id from another workspace is silently dropped
        rows = (
            db.query(Skill.id)
            .filter(Skill.workspace_id == workspace_id, Skill.id.in_(unique_ids))
            .all()
        )
        found = {row[0] for row in rows}
        valid_ids = [sid for sid in unique_ids if sid in found]
    db.query(AgentSkill).filter(AgentSkill.agent_id == agent_id).delete(synchronize_session=False)
    for sid in valid_ids:
        db.add(AgentSkill(agent_id=agent_id, skill_id=sid))
    return valid_ids


def load_agent_skills(db: Session, agent: Agent | None) -> list[LoadedSkill]:
    """Loads the skills attached to an agent, scoped to its workspace.

    Args:
        db (Session): Database session.
        agent (Agent | None): Executing agent.

    Returns:
        list[LoadedSkill]: Skills sorted by name, empty without an agent.
    """
    if agent is None or not agent.workspace_id:
        return []
    rows = (
        db.query(Skill)
        .join(AgentSkill, AgentSkill.skill_id == Skill.id)
        .filter(AgentSkill.agent_id == agent.id, Skill.workspace_id == agent.workspace_id)
        .options(selectinload(Skill.resources))
        .order_by(Skill.name)
        .all()
    )
    return [
        LoadedSkill(
            name=row.name,
            description=row.description,
            instructions=row.instructions,
            resources={res.filename: res.content for res in row.resources},
        )
        for row in rows
    ]


def skills_catalog_prompt(skills: list[LoadedSkill]) -> str:
    """Builds the system prompt block listing the agent's skills.

    Args:
        skills (list[LoadedSkill]): Agent skills.

    Returns:
        str: Prompt block, or an empty string without skills.
    """
    if not skills:
        return ""
    # [Defense] Older rows may hold line breaks; never let one split the list
    lines = "\n".join(f"- {skill.name}: {one_line(skill.description)}" for skill in skills)
    return (
        "## Skills\n"
        "You have skills: detailed instructions for specific tasks. When a request matches a "
        f"skill's description, call {LOAD_SKILL_TOOL} with its name before answering, then "
        "follow the loaded instructions. Load only the skills you need.\n"
        f"{lines}"
    )


def with_skills_catalog(system_prompt: str | None, skills: list[LoadedSkill]) -> str | None:
    """Appends the skills catalog to an agent's system prompt.

    Args:
        system_prompt (str | None): Agent instructions.
        skills (list[LoadedSkill]): Agent skills.

    Returns:
        str | None: The prompt with the catalog, or the original prompt without skills.
    """
    catalog = skills_catalog_prompt(skills)
    if not catalog:
        return system_prompt
    return f"{system_prompt or ''}\n\n{catalog}".strip()


class _LoadSkillArgs(BaseModel):
    """Arguments of the ``load_skill`` tool."""

    name: str = Field(..., description="Name of the skill to load, as listed in the Skills section")


class _ReadResourceArgs(BaseModel):
    """Arguments of the ``read_skill_resource`` tool."""

    skill: str = Field(..., description="Name of the skill that owns the file")
    filename: str = Field(..., description="File name listed by load_skill")


def build_skill_tools(skills: list[LoadedSkill]) -> list[StructuredTool]:
    """Builds the tools that let an agent load its skills.

    Args:
        skills (list[LoadedSkill]): Agent skills, already loaded for this request.

    Returns:
        list[StructuredTool]: ``load_skill`` (and ``read_skill_resource`` when a skill has
        files), or an empty list without skills.
    """
    if not skills:
        return []
    by_name = {skill.name: skill for skill in skills}
    available = ", ".join(sorted(by_name))

    def _load(name: str) -> str:
        """Returns the full instructions of one of the agent's skills.

        Args:
            name (str): Skill name.

        Returns:
            str: Instructions and file list, or an error naming the available skills.
        """
        skill = by_name.get(name.strip())
        if skill is None:
            return json.dumps({"error": f"Unknown skill '{name}'. Available skills: {available}."})
        files = ""
        if skill.resources:
            listed = "\n".join(f"- {filename}" for filename in sorted(skill.resources))
            files = (
                f"\n\n## Files of this skill\nRead one with {READ_RESOURCE_TOOL} "
                f"(skill: {skill.name}).\n{listed}"
            )
        return f"# Skill: {skill.name}\n\n{skill.instructions}{files}"

    def _read(skill: str, filename: str) -> str:
        """Returns one file of one of the agent's skills.

        Args:
            skill (str): Skill name.
            filename (str): File name.

        Returns:
            str: File content, or an error listing what exists.
        """
        owner = by_name.get(skill.strip())
        if owner is None:
            return json.dumps({"error": f"Unknown skill '{skill}'. Available skills: {available}."})
        content = owner.resources.get(filename.strip())
        if content is None:
            names = ", ".join(sorted(owner.resources)) or "none"
            return json.dumps(
                {"error": f"No file '{filename}' in skill '{skill}'. Files: {names}."}
            )
        return content

    tools = [
        StructuredTool.from_function(
            metadata=dict(READ_ONLY),
            func=_load,
            name=LOAD_SKILL_TOOL,
            description=(
                "Load the full instructions of one of your skills (listed in the Skills section "
                "of your instructions). Call it before answering a request that matches a "
                f"skill's description. Available skills: {available}."
            ),
            args_schema=_LoadSkillArgs,
        )
    ]
    if any(skill.resources for skill in skills):
        tools.append(
            StructuredTool.from_function(
                metadata=dict(READ_ONLY),
                func=_read,
                name=READ_RESOURCE_TOOL,
                description=(
                    "Read a file (template, example, reference) of a skill you loaded with "
                    f"{LOAD_SKILL_TOOL}."
                ),
                args_schema=_ReadResourceArgs,
            )
        )
    return tools
