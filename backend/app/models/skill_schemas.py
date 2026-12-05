"""Pydantic request and response contracts for the skills API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

SKILL_NAME_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
MAX_NAME_CHARS = 64
MAX_DESCRIPTION_CHARS = 1024
MAX_INSTRUCTIONS_CHARS = 50_000
MAX_RESOURCE_CHARS = 100_000
MAX_RESOURCES_PER_SKILL = 20


def one_line(text: str) -> str:
    """Collapses line breaks and repeated spaces into single spaces.

    A skill description is listed as one ``- name: description`` line in the agent's prompt;
    a line break would split that list and could read as another skill.

    Args:
        text (str): Description as typed or read from a SKILL.md frontmatter.

    Returns:
        str: The same words on one line.
    """
    return " ".join(text.split())


class SkillResourceInput(BaseModel):
    """A text file attached to a skill.

    Attributes:
        filename (str): File name, unique within the skill.
        content (str): Text content.
    """

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(..., min_length=1, max_length=120, pattern=r"^[\w][\w .()-]*$")
    content: str = Field(..., max_length=MAX_RESOURCE_CHARS)


class SkillCreate(BaseModel):
    """Creates a workspace skill.

    Attributes:
        name (str): Slug unique in the workspace, e.g. ``meeting-minutes``.
        description (str): When the skill applies; agents read it to decide to load the skill.
        instructions (str): Full Markdown instructions.
        resources (list[SkillResourceInput]): Optional text files.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=MAX_NAME_CHARS, pattern=SKILL_NAME_PATTERN)
    description: str = Field(..., min_length=1, max_length=MAX_DESCRIPTION_CHARS)
    instructions: str = Field(..., min_length=1, max_length=MAX_INSTRUCTIONS_CHARS)
    resources: list[SkillResourceInput] = Field(
        default_factory=list, max_length=MAX_RESOURCES_PER_SKILL
    )

    @field_validator("description", mode="before")
    @classmethod
    def _description_on_one_line(cls, value: object) -> object:
        """Puts the description on one line before its length is checked.

        Args:
            value (object): Raw description.

        Returns:
            object: The collapsed text, or the value unchanged when it is not text.
        """
        return one_line(value) if isinstance(value, str) else value


class SkillUpdate(BaseModel):
    """Changes a skill; omitted fields keep their value, ``resources`` replaces the whole list.

    Attributes:
        name (str | None): New slug.
        description (str | None): New description.
        instructions (str | None): New instructions.
        resources (list[SkillResourceInput] | None): New full list of files.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(
        default=None, min_length=1, max_length=MAX_NAME_CHARS, pattern=SKILL_NAME_PATTERN
    )
    description: str | None = Field(default=None, min_length=1, max_length=MAX_DESCRIPTION_CHARS)
    instructions: str | None = Field(default=None, min_length=1, max_length=MAX_INSTRUCTIONS_CHARS)
    resources: list[SkillResourceInput] | None = Field(
        default=None, max_length=MAX_RESOURCES_PER_SKILL
    )

    @field_validator("description", mode="before")
    @classmethod
    def _description_on_one_line(cls, value: object) -> object:
        """Puts the description on one line before its length is checked.

        Args:
            value (object): Raw description.

        Returns:
            object: The collapsed text, or the value unchanged when it is not text.
        """
        return one_line(value) if isinstance(value, str) else value


class SkillResourceResponse(BaseModel):
    """A skill file with its content.

    Attributes:
        filename (str): File name.
        content (str): Text content.
    """

    model_config = ConfigDict(from_attributes=True)

    filename: str
    content: str


class SkillParseRequest(BaseModel):
    """A SKILL.md text pasted in the form, to split into its fields.

    Attributes:
        content (str): Full text, starting with the frontmatter.
    """

    model_config = ConfigDict(extra="forbid")

    content: str = Field(..., min_length=1, max_length=MAX_INSTRUCTIONS_CHARS + 2_000)


class SkillParseResponse(BaseModel):
    """Fields read from a pasted SKILL.md text.

    Attributes:
        name (str): Name from the frontmatter.
        description (str): Description from the frontmatter, on one line.
        instructions (str): Markdown after the frontmatter.
    """

    name: str
    description: str
    instructions: str


class SkillResponse(BaseModel):
    """Public representation of a skill.

    Attributes:
        id (str): Skill UUID.
        name (str): Slug.
        description (str): When the skill applies.
        instructions (str): Full instructions.
        resources (list[SkillResourceResponse]): Attached files.
        agent_count (int): Number of agents using the skill.
        created_by (str | None): Creator user UUID.
        can_edit (bool): Whether the caller may change or delete it.
        created_at (datetime): Creation timestamp.
        updated_at (datetime): Last modification timestamp.
    """

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    instructions: str
    resources: list[SkillResourceResponse] = Field(default_factory=list)
    agent_count: int = 0
    created_by: str | None = None
    can_edit: bool = False
    created_at: datetime
    updated_at: datetime
