"""Agent versioning: publish the draft, serve published versions, roll back and restore.

An agent row is its editable draft. Publishing freezes it into an immutable ``AgentVersion``
and makes that version active: chat traffic then runs the version, so later draft edits never
reach users until the next publish. Dependencies are frozen too: skill contents are copied into
the snapshot and sub-agents are pinned to one of their own versions.

Credentials (API key, base URL, provider configuration) and presentation settings (avatar,
visibility, sharing) are deliberately not versioned: rotating a key or sharing an agent must not
require a new release.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any

from fastapi import status
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models.entities import Agent
from app.models.observability import LlmCall
from app.models.runs import AgentRun
from app.models.skills import AgentSkill
from app.models.subagents import AgentSubagent
from app.models.versions import AgentVersion
from app.services.skills import LoadedSkill, load_agent_skills, sync_agent_skills
from app.services.subagents import (
    AGENT_KIND,
    SUBAGENT_KIND,
    load_agent_subagents,
    sync_agent_subagents,
)

# [Contract] Fields that change how the agent behaves; everything else stays live on the agent
VERSIONED_FIELDS: tuple[str, ...] = (
    "name",
    "description",
    "instructions",
    "provider_id",
    "model_name",
    "temperature",
    "max_tokens",
    "enable_reasoning",
    "reasoning_effort",
    "tools",
    "knowledge",
    "policies",
    "subagent_settings",
    "run_limits",
)

_FAILED_RUN_STATUSES = ("failed", "timed_out")


@dataclass
class RuntimeAgent:
    """Agent configuration resolved for one run: a published version or the draft.

    Attributes:
        agent (Agent): Configuration to run. For a published version this is a transient copy
            that must never be added to a database session.
        version_id (str | None): Version UUID, or None when the draft runs.
        version_number (int | None): Version number, or None when the draft runs.
        skills (list[LoadedSkill]): Skills available to the run.
        subagents (list[Agent]): Sub-agents listed in the prompt catalog.
        subagent_versions (dict[str, str | None]): Pinned version per sub-agent id; None lets
            the sub-agent run its own active version (or its draft in a draft run).
        use_draft (bool): Whether this is a draft test run, propagated to sub-agents.
    """

    agent: Agent
    version_id: str | None
    version_number: int | None
    skills: list[LoadedSkill]
    subagents: list[Agent]
    subagent_versions: dict[str, str | None] = field(default_factory=dict)
    use_draft: bool = False


@dataclass
class VersionState:
    """Publication state of an agent, shown on cards and in the editor.

    Attributes:
        active_version_id (str | None): Version served to chat traffic.
        active_version_number (int | None): Its number.
        has_unpublished_changes (bool): Whether the draft differs from the active version.
    """

    active_version_id: str | None
    active_version_number: int | None
    has_unpublished_changes: bool


@dataclass
class VersionMetrics:
    """Usage of one version, measured from its runs and LLM calls.

    Attributes:
        runs (int): Agent runs (chat turns) executed by the version.
        conversations (int): Distinct conversations those runs belong to.
        failed_runs (int): Runs that failed or hit their time limit.
        cost_usd (Decimal): Cost of the agent's own LLM calls (sub-agent calls are billed to
            the sub-agent).
    """

    runs: int = 0
    conversations: int = 0
    failed_runs: int = 0
    cost_usd: Decimal = Decimal(0)


def _normalized(value: Any) -> Any:
    """Round-trips a value through JSON so live and stored configurations compare equal.

    Args:
        value (Any): JSON-compatible value.

    Returns:
        Any: Value as it would be read back from a JSON column.
    """
    return json.loads(json.dumps(value, default=str))


def stable_hash(value: Any) -> str:
    """Hashes a JSON-compatible value independently of key order.

    Args:
        value (Any): Value to hash.

    Returns:
        str: Hex SHA-256 digest.
    """
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _linked_ids(db: Session, agent_id: str) -> tuple[list[str], list[str]]:
    """Loads the skill and sub-agent ids attached to an agent draft.

    Args:
        db (Session): Database session.
        agent_id (str): Agent UUID.

    Returns:
        tuple[list[str], list[str]]: Skill ids and sub-agent ids.
    """
    skill_ids = [
        row[0] for row in db.query(AgentSkill.skill_id).filter(AgentSkill.agent_id == agent_id)
    ]
    subagent_ids = [
        row[0]
        for row in db.query(AgentSubagent.subagent_id).filter(AgentSubagent.agent_id == agent_id)
    ]
    return skill_ids, subagent_ids


def draft_config(
    agent: Agent,
    skill_ids: list[str],
    subagent_ids: list[str],
) -> dict[str, Any]:
    """Builds the versioned configuration of an agent draft.

    Args:
        agent (Agent): Agent draft.
        skill_ids (list[str]): Attached skill ids.
        subagent_ids (list[str]): Attached sub-agent ids.

    Returns:
        dict[str, Any]: Versioned fields plus sorted skill and sub-agent ids.
    """
    config: dict[str, Any] = {name: _normalized(getattr(agent, name)) for name in VERSIONED_FIELDS}
    config["skill_ids"] = sorted(skill_ids)
    config["subagent_ids"] = sorted(subagent_ids)
    return config


def load_draft_config(db: Session, agent: Agent) -> dict[str, Any]:
    """Loads the versioned configuration of an agent draft with its links.

    Args:
        db (Session): Database session.
        agent (Agent): Agent draft.

    Returns:
        dict[str, Any]: Draft configuration.
    """
    skill_ids, subagent_ids = _linked_ids(db, agent.id)
    return draft_config(agent, skill_ids, subagent_ids)


def version_states(
    db: Session,
    agents: list[Agent],
    skills_map: dict[str, list[str]],
    subagents_map: dict[str, list[str]],
) -> dict[str, VersionState]:
    """Computes the publication state of a batch of agents in two queries.

    Args:
        db (Session): Database session.
        agents (list[Agent]): Agents to inspect.
        skills_map (dict[str, list[str]]): Skill ids by agent id.
        subagents_map (dict[str, list[str]]): Sub-agent ids by agent id.

    Returns:
        dict[str, VersionState]: State by agent id.
    """
    active_ids = [a.active_version_id for a in agents if a.active_version_id]
    active_rows = (
        {
            row.id: (row.number, row.config_hash)
            for row in db.query(AgentVersion.id, AgentVersion.number, AgentVersion.config_hash)
            .filter(AgentVersion.id.in_(active_ids))
            .all()
        }
        if active_ids
        else {}
    )
    states: dict[str, VersionState] = {}
    for agent in agents:
        active = active_rows.get(agent.active_version_id or "")
        if active is None:
            states[agent.id] = VersionState(None, None, False)
            continue
        draft_hash = stable_hash(
            draft_config(agent, skills_map.get(agent.id, []), subagents_map.get(agent.id, []))
        )
        states[agent.id] = VersionState(agent.active_version_id, active[0], draft_hash != active[1])
    return states


def find_version(db: Session, agent: Agent, ref: str) -> AgentVersion:
    """Finds a version of an agent by UUID or number (``3`` or ``v3``).

    Args:
        db (Session): Database session.
        agent (Agent): Owning agent.
        ref (str): Version UUID or number.

    Returns:
        AgentVersion: Matching version.

    Raises:
        DomainError: 404 when the agent has no such version.
    """
    cleaned = ref.strip().lower()
    digits = cleaned[1:] if cleaned.startswith("v") else cleaned
    query = db.query(AgentVersion).filter(AgentVersion.agent_id == agent.id)
    if digits.isdigit():
        version = query.filter(AgentVersion.number == int(digits)).first()
    else:
        version = query.filter(AgentVersion.id == ref.strip()).first()
    if version is None:
        raise DomainError(
            message=f"Version '{ref}' of this agent does not exist.",
            error_code="VERSION_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return version


def list_versions(db: Session, agent_id: str) -> list[AgentVersion]:
    """Lists the versions of an agent, newest first.

    Args:
        db (Session): Database session.
        agent_id (str): Agent UUID.

    Returns:
        list[AgentVersion]: Versions.
    """
    return (
        db.query(AgentVersion)
        .filter(AgentVersion.agent_id == agent_id)
        .order_by(AgentVersion.number.desc())
        .all()
    )


def _pin_subagents(
    db: Session, agent: Agent, subagent_ids: list[str], user_id: str | None
) -> list[dict[str, Any]]:
    """Pins each sub-agent of a chat agent to its active version.

    A sub-agent that was never published gets its draft published as its first version, so a
    published chat agent never depends on a draft.

    Args:
        db (Session): Database session.
        agent (Agent): Chat agent being published.
        subagent_ids (list[str]): Attached sub-agent ids.
        user_id (str | None): Publishing user.

    Returns:
        list[dict[str, Any]]: Pins with id, name, description, version id and number.
    """
    if not subagent_ids:
        return []
    subagents = (
        db.query(Agent)
        .filter(
            Agent.id.in_(subagent_ids),
            Agent.workspace_id == agent.workspace_id,
            Agent.kind == SUBAGENT_KIND,
        )
        .order_by(Agent.name)
        .all()
    )
    pins: list[dict[str, Any]] = []
    for sub in subagents:
        version = db.get(AgentVersion, sub.active_version_id) if sub.active_version_id else None
        if version is None:
            version = publish_version(db, sub, user_id, f"Published with {agent.name}")
        config = version.snapshot.get("config", {})
        pins.append(
            {
                "id": sub.id,
                "name": config.get("name", sub.name),
                "description": config.get("description", sub.description),
                "version_id": version.id,
                "number": version.number,
            }
        )
    return pins


def publish_version(
    db: Session, agent: Agent, user_id: str | None, note: str | None = None
) -> AgentVersion:
    """Freezes the agent draft into a new version and makes it active.

    The caller commits the session.

    Args:
        db (Session): Database session.
        agent (Agent): Agent draft to publish.
        user_id (str | None): Publishing user.
        note (str | None, optional): Release note. Defaults to None.

    Returns:
        AgentVersion: The new active version.

    Raises:
        DomainError: 409 when the draft is identical to the active version.
    """
    config = load_draft_config(db, agent)
    skills = [asdict(skill) for skill in load_agent_skills(db, agent)]
    pins = _pin_subagents(db, agent, config["subagent_ids"], user_id)
    snapshot = {"config": config, "skills": skills, "subagents": pins}
    content_hash = stable_hash(snapshot)
    active = db.get(AgentVersion, agent.active_version_id) if agent.active_version_id else None
    if active is not None and active.content_hash == content_hash:
        raise DomainError(
            message=f"Nothing to publish: the draft is identical to the active version v{active.number}.",
            error_code="VERSION_UNCHANGED",
            status_code=status.HTTP_409_CONFLICT,
        )
    # [Numbering] The unique (agent_id, number) constraint rejects a concurrent duplicate
    last_number = (
        db.query(func.max(AgentVersion.number)).filter(AgentVersion.agent_id == agent.id).scalar()
    )
    version = AgentVersion(
        agent_id=agent.id,
        workspace_id=agent.workspace_id,
        number=(last_number or 0) + 1,
        note=(note or "").strip()[:500] or None,
        snapshot=snapshot,
        config_hash=stable_hash(config),
        content_hash=content_hash,
        created_by=user_id,
    )
    db.add(version)
    db.flush()
    agent.active_version_id = version.id
    return version


def activate_version(agent: Agent, version: AgentVersion) -> None:
    """Makes a version the one served to chat traffic (rollback or roll forward).

    Args:
        agent (Agent): Owning agent.
        version (AgentVersion): Version to serve.
    """
    agent.active_version_id = version.id


def restore_to_draft(db: Session, agent: Agent, version: AgentVersion) -> list[str]:
    """Copies a version's configuration back into the agent draft.

    Skills and sub-agents are re-attached by reference: their shared contents are never
    overwritten, and links to deleted ones are dropped.

    Args:
        db (Session): Database session.
        agent (Agent): Agent whose draft is replaced.
        version (AgentVersion): Version to restore.

    Returns:
        list[str]: Warnings about parts that could not be restored.
    """
    config = version.snapshot.get("config", {})
    warnings: list[str] = []
    for name in VERSIONED_FIELDS:
        if name not in config:
            continue
        if name == "name" and agent.kind == SUBAGENT_KIND and config[name] != agent.name:
            # [Delegation] Sub-agents are called by name, so names stay unique in a workspace
            taken = (
                db.query(Agent.id)
                .filter(
                    Agent.workspace_id == agent.workspace_id,
                    Agent.kind == SUBAGENT_KIND,
                    Agent.id != agent.id,
                    func.lower(Agent.name) == str(config[name]).strip().lower(),
                )
                .first()
            )
            if taken is not None:
                warnings.append(
                    f"Name '{config[name]}' is used by another sub-agent; kept '{agent.name}'."
                )
                continue
        setattr(agent, name, config[name])
    wanted_skills = list(config.get("skill_ids", []))
    kept_skills = sync_agent_skills(db, agent.id, agent.workspace_id or "", wanted_skills)
    if len(kept_skills) < len(wanted_skills):
        missing = len(wanted_skills) - len(kept_skills)
        warnings.append(f"{missing} skill(s) of v{version.number} no longer exist.")
    if agent.kind == AGENT_KIND:
        wanted_subs = list(config.get("subagent_ids", []))
        kept_subs = sync_agent_subagents(db, agent, agent.workspace_id or "", wanted_subs)
        if len(kept_subs) < len(wanted_subs):
            missing = len(wanted_subs) - len(kept_subs)
            warnings.append(f"{missing} sub-agent(s) of v{version.number} no longer exist.")
    return warnings


def materialize_agent(agent: Agent, config: dict[str, Any]) -> Agent:
    """Builds a transient agent combining a frozen configuration with live credentials.

    Args:
        agent (Agent): Persistent agent providing identity, credentials and sharing settings.
        config (dict[str, Any]): Versioned configuration.

    Returns:
        Agent: Transient copy; never add it to a database session.
    """
    copy = Agent(
        id=agent.id,
        workspace_id=agent.workspace_id,
        created_by=agent.created_by,
        avatar=agent.avatar,
        provider_config_id=agent.provider_config_id,
        api_key_encrypted=agent.api_key_encrypted,
        base_url=agent.base_url,
        is_default=agent.is_default,
        visibility=agent.visibility,
        kind=agent.kind,
        active_version_id=agent.active_version_id,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )
    for name in VERSIONED_FIELDS:
        setattr(copy, name, config[name] if name in config else getattr(agent, name))
    return copy


def resolve_runtime_agent(
    db: Session,
    agent: Agent,
    *,
    use_draft: bool = False,
    version_id: str | None = None,
) -> RuntimeAgent:
    """Resolves what a run executes: a pinned version, the active version or the draft.

    Args:
        db (Session): Database session.
        agent (Agent): Persistent agent.
        use_draft (bool, optional): Run the draft (editor test runs). Defaults to False.
        version_id (str | None, optional): Pinned version, used for sub-agents of a
            published chat agent. Defaults to None.

    Returns:
        RuntimeAgent: Resolved configuration.

    Raises:
        DomainError: 409 when the pinned or active version no longer exists.
    """
    target_id = version_id or (None if use_draft else agent.active_version_id)
    if target_id is None:
        subagents = load_agent_subagents(db, agent)
        return RuntimeAgent(
            agent=agent,
            version_id=None,
            version_number=None,
            skills=load_agent_skills(db, agent),
            subagents=subagents,
            subagent_versions={sub.id: None for sub in subagents},
            use_draft=use_draft,
        )
    version = (
        db.query(AgentVersion)
        .filter(AgentVersion.id == target_id, AgentVersion.agent_id == agent.id)
        .first()
    )
    if version is None:
        raise DomainError(
            message=f"The published version of '{agent.name}' no longer exists.",
            error_code="VERSION_NOT_FOUND",
            status_code=status.HTTP_409_CONFLICT,
        )
    snapshot = version.snapshot
    pins = [pin for pin in snapshot.get("subagents", []) if isinstance(pin, dict)]
    existing = (
        {
            row[0]
            for row in db.query(Agent.id).filter(
                Agent.id.in_([pin["id"] for pin in pins]),
                Agent.workspace_id == agent.workspace_id,
                Agent.kind == SUBAGENT_KIND,
            )
        }
        if pins and agent.kind == AGENT_KIND
        else set()
    )
    # [Catalog] Names and descriptions come from the pinned versions, not the live drafts
    subagents = [
        Agent(
            id=pin["id"],
            workspace_id=agent.workspace_id,
            name=pin.get("name") or "",
            description=pin.get("description"),
            kind=SUBAGENT_KIND,
        )
        for pin in pins
        if pin["id"] in existing
    ]
    return RuntimeAgent(
        agent=materialize_agent(agent, snapshot.get("config", {})),
        version_id=version.id,
        version_number=version.number,
        skills=[LoadedSkill(**skill) for skill in snapshot.get("skills", [])],
        subagents=subagents,
        subagent_versions={pin["id"]: pin.get("version_id") for pin in pins},
        use_draft=False,
    )


def version_metrics(db: Session, agent_id: str) -> dict[str, VersionMetrics]:
    """Aggregates the usage of each version of an agent.

    Args:
        db (Session): Database session.
        agent_id (str): Agent UUID.

    Returns:
        dict[str, VersionMetrics]: Metrics by version UUID.
    """
    metrics: dict[str, VersionMetrics] = {}
    run_rows = (
        db.query(
            AgentRun.agent_version_id,
            func.count(AgentRun.id),
            func.count(func.distinct(AgentRun.session_id)),
            func.sum(case((AgentRun.status.in_(_FAILED_RUN_STATUSES), 1), else_=0)),
        )
        .filter(AgentRun.agent_id == agent_id, AgentRun.agent_version_id.is_not(None))
        .group_by(AgentRun.agent_version_id)
        .all()
    )
    for version_id, runs, conversations, failed in run_rows:
        metrics[str(version_id)] = VersionMetrics(
            runs=int(runs or 0), conversations=int(conversations or 0), failed_runs=int(failed or 0)
        )
    cost_rows = (
        db.query(LlmCall.agent_version_id, func.sum(LlmCall.cost_usd))
        .filter(
            LlmCall.agent_id == agent_id,
            LlmCall.agent_version_id.is_not(None),
            # [Evaluations] Test traffic is not usage of the version by its users
            LlmCall.eval_result_id.is_(None),
        )
        .group_by(LlmCall.agent_version_id)
        .all()
    )
    for version_id, cost in cost_rows:
        metrics.setdefault(str(version_id), VersionMetrics()).cost_usd = Decimal(cost or 0)
    return metrics
