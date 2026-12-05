"""Relational models for agent skills.

A skill is a reusable piece of know-how of a workspace: a short name and description that tell an
agent when it applies, detailed Markdown instructions, and optional text resources (templates,
examples, reference sheets). Agents only see the name and description of their skills in the
system prompt and load the full instructions on demand, so many skills can be attached without
bloating every request.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.entities import current_utc_time, generate_uuid


class Skill(Base):
    """A workspace skill that agents can load on demand.

    Attributes:
        id (str): Primary key UUID string identifier.
        workspace_id (str): Owning workspace UUID.
        name (str): Unique slug within the workspace (lowercase letters, digits, hyphens).
        description (str): When the skill applies; shown to agents in their system prompt.
        instructions (str): Full Markdown instructions loaded by the agent when needed.
        created_by (str | None): Creator user UUID.
        created_at (datetime): Creation timestamp.
        updated_at (datetime): Last modification timestamp.
        resources (list[SkillResource]): Text files attached to the skill.
    """

    __tablename__ = "skills"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_skills_workspace_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE", name="skills_workspace_id_fkey"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(1024), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL", name="skills_created_by_fkey"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_utc_time, onupdate=current_utc_time
    )

    resources: Mapped[list["SkillResource"]] = relationship(
        "SkillResource",
        back_populates="skill",
        cascade="all, delete-orphan",
        order_by="SkillResource.filename",
    )


class SkillResource(Base):
    """A text file attached to a skill (template, example, reference sheet).

    Attributes:
        id (str): Primary key UUID string identifier.
        skill_id (str): Parent skill UUID.
        filename (str): File name, unique within the skill.
        content (str): Text content read by the agent on demand.
        created_at (datetime): Creation timestamp.
        skill (Skill): Parent skill.
    """

    __tablename__ = "skill_resources"
    __table_args__ = (
        UniqueConstraint("skill_id", "filename", name="uq_skill_resources_skill_filename"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    skill_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("skills.id", ondelete="CASCADE", name="skill_resources_skill_id_fkey"),
        nullable=False,
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(120), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)

    skill: Mapped[Skill] = relationship("Skill", back_populates="resources")


class AgentSkill(Base):
    """Links an agent to a skill it may load.

    Attributes:
        id (str): Primary key UUID string identifier.
        agent_id (str): Agent UUID.
        skill_id (str): Skill UUID.
        created_at (datetime): Timestamp when the skill was attached.
    """

    __tablename__ = "agent_skills"
    __table_args__ = (UniqueConstraint("agent_id", "skill_id", name="uq_agent_skills_agent_skill"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    agent_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("agents.id", ondelete="CASCADE", name="agent_skills_agent_id_fkey"),
        nullable=False,
        index=True,
    )
    skill_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("skills.id", ondelete="CASCADE", name="agent_skills_skill_id_fkey"),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
