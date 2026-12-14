"""Pydantic request and response schemas for agent versioning endpoints."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


class VersionPublishRequest(BaseModel):
    """Request to publish the agent draft as a new version.

    Attributes:
        note (str): Release note describing what changed; required and not blank.
    """

    note: str = Field(..., min_length=1, max_length=500)

    @field_validator("note")
    @classmethod
    def _require_text(cls, value: str) -> str:
        """Rejects blank notes so every version in the history says what changed.

        Args:
            value (str): The raw release note.

        Returns:
            str: The note without surrounding whitespace.

        Raises:
            ValueError: If the note holds only whitespace.
        """
        stripped = value.strip()
        if not stripped:
            raise ValueError("Describe what changed in this version before publishing.")
        return stripped


class VersionMetricsResponse(BaseModel):
    """Usage of one version.

    Attributes:
        runs (int): Chat turns executed by the version.
        conversations (int): Distinct conversations of those turns.
        failed_runs (int): Turns that failed or timed out.
        cost_usd (float): Cost of the agent's own LLM calls, sub-agents excluded.
    """

    runs: int = 0
    conversations: int = 0
    failed_runs: int = 0
    cost_usd: float = 0.0


class VersionSummaryResponse(BaseModel):
    """One published version in the history list.

    Attributes:
        id (str): Version UUID, the stable reference.
        number (int): Human-facing number.
        note (str | None): Release note.
        created_at (datetime): Publication time.
        created_by_name (str | None): Name (or email) of the publisher.
        content_hash (str): SHA-256 of the frozen snapshot.
        is_active (bool): Whether chat traffic runs this version.
        metrics (VersionMetricsResponse): Usage of the version.
    """

    id: str
    number: int
    note: str | None = None
    created_at: datetime
    created_by_name: str | None = None
    content_hash: str
    is_active: bool
    metrics: VersionMetricsResponse


class VersionListResponse(BaseModel):
    """Version history of an agent with its publication state.

    Attributes:
        active_version_id (str | None): Version served to chat traffic.
        active_version_number (int | None): Its number.
        has_unpublished_changes (bool): Whether the draft differs from the active version.
        versions (list[VersionSummaryResponse]): Versions, newest first.
    """

    active_version_id: str | None = None
    active_version_number: int | None = None
    has_unpublished_changes: bool = False
    versions: list[VersionSummaryResponse] = Field(default_factory=list)


class VersionSkillResponse(BaseModel):
    """A skill as frozen in a version.

    Attributes:
        name (str): Skill slug.
        description (str): When the skill applies.
        content_hash (str): Hash of its instructions and files, to spot content changes.
    """

    name: str
    description: str
    content_hash: str


class VersionSubagentResponse(BaseModel):
    """A sub-agent pin of a version.

    Attributes:
        id (str): Sub-agent UUID.
        name (str): Sub-agent name.
        version_id (str | None): Pinned version; None in a draft, which runs active versions.
        number (int | None): Pinned version number.
    """

    id: str
    name: str
    version_id: str | None = None
    number: int | None = None


class VersionDetailResponse(BaseModel):
    """Full configuration of a version or of the draft, used to compare them.

    Attributes:
        id (str | None): Version UUID; None for the draft.
        number (int | None): Version number; None for the draft.
        note (str | None): Release note.
        created_at (datetime | None): Publication time; None for the draft.
        created_by_name (str | None): Publisher.
        content_hash (str | None): Snapshot hash; None for the draft.
        config (dict[str, Any]): Versioned fields with skill and sub-agent ids.
        skills (list[VersionSkillResponse]): Skills of the configuration.
        subagents (list[VersionSubagentResponse]): Sub-agents of the configuration.
    """

    id: str | None = None
    number: int | None = None
    note: str | None = None
    created_at: datetime | None = None
    created_by_name: str | None = None
    content_hash: str | None = None
    config: dict[str, Any]
    skills: list[VersionSkillResponse] = Field(default_factory=list)
    subagents: list[VersionSubagentResponse] = Field(default_factory=list)


class VersionRestoreResponse(BaseModel):
    """Result of copying a version back into the draft.

    Attributes:
        restored_number (int): Version copied into the draft.
        warnings (list[str]): Parts that could not be restored (deleted skills or sub-agents).
    """

    restored_number: int
    warnings: list[str] = Field(default_factory=list)
