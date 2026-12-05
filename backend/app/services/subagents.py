"""Sub-agents: links between chat agents and the workers they may delegate to.

A sub-agent is an agent of kind ``subagent``. Chat agents only see the name and description of
their sub-agents in the system prompt; the description tells the agent when to delegate. One
level only: sub-agents cannot have sub-agents, which rules out recursion and cycles.
"""

from sqlalchemy.orm import Session

from app.models.agent import SubagentSettings
from app.models.entities import Agent
from app.models.subagents import AgentSubagent

AGENT_KIND = "agent"
SUBAGENT_KIND = "subagent"
DELEGATE_TOOL = "delegate_task"


def subagent_ids_map(db: Session, agent_ids: list[str]) -> dict[str, list[str]]:
    """Loads attached sub-agent UUIDs keyed by agent ID for a batch of agents.

    Args:
        db (Session): Database session.
        agent_ids (list[str]): Agent UUIDs.

    Returns:
        dict[str, list[str]]: Sub-agent UUIDs by agent id.
    """
    if not agent_ids:
        return {}
    rows = (
        db.query(AgentSubagent.agent_id, AgentSubagent.subagent_id)
        .filter(AgentSubagent.agent_id.in_(agent_ids))
        .all()
    )
    mapping: dict[str, list[str]] = {}
    for agent_id, subagent_id in rows:
        mapping.setdefault(agent_id, []).append(subagent_id)
    return mapping


def sync_agent_subagents(
    db: Session, agent: Agent, workspace_id: str, subagent_ids: list[str]
) -> list[str]:
    """Replaces the sub-agents of a chat agent, keeping only valid sub-agents.

    Args:
        db (Session): Database session.
        agent (Agent): Delegating agent; sub-agents themselves never get sub-agents.
        workspace_id (str): Workspace UUID; agents of other workspaces are ignored.
        subagent_ids (list[str]): Wanted sub-agent UUIDs.

    Returns:
        list[str]: Sub-agent UUIDs actually attached.
    """
    unique_ids = list(
        dict.fromkeys(sid.strip() for sid in subagent_ids if sid.strip() and sid != agent.id)
    )
    valid_ids: list[str] = []
    # [One Level] A sub-agent cannot delegate, so links are only kept for chat agents
    if unique_ids and agent.kind == AGENT_KIND:
        # [Tenant Isolation] Forged ids, other workspaces and chat agents are silently dropped
        rows = (
            db.query(Agent.id)
            .filter(
                Agent.workspace_id == workspace_id,
                Agent.kind == SUBAGENT_KIND,
                Agent.id.in_(unique_ids),
            )
            .all()
        )
        found = {row[0] for row in rows}
        valid_ids = [sid for sid in unique_ids if sid in found]
    db.query(AgentSubagent).filter(AgentSubagent.agent_id == agent.id).delete(
        synchronize_session=False
    )
    for sid in valid_ids:
        db.add(AgentSubagent(agent_id=agent.id, subagent_id=sid))
    return valid_ids


def load_agent_subagents(db: Session, agent: Agent | None) -> list[Agent]:
    """Loads the sub-agents a chat agent may delegate to, scoped to its workspace.

    Args:
        db (Session): Database session.
        agent (Agent | None): Executing agent.

    Returns:
        list[Agent]: Sub-agents sorted by name, empty without an agent or for a sub-agent.
    """
    if agent is None or not agent.workspace_id or agent.kind != AGENT_KIND:
        return []
    return (
        db.query(Agent)
        .join(AgentSubagent, AgentSubagent.subagent_id == Agent.id)
        .filter(
            AgentSubagent.agent_id == agent.id,
            Agent.workspace_id == agent.workspace_id,
            Agent.kind == SUBAGENT_KIND,
        )
        .order_by(Agent.name)
        .all()
    )


def subagent_settings_of(agent: Agent) -> SubagentSettings:
    """Reads a sub-agent's run limits, falling back to defaults for missing values.

    Args:
        agent (Agent): Sub-agent record.

    Returns:
        SubagentSettings: Validated settings.
    """
    raw = agent.subagent_settings if isinstance(agent.subagent_settings, dict) else {}
    return SubagentSettings.model_validate(raw)


def with_subagents_catalog(system_prompt: str | None, subagents: list[Agent]) -> str | None:
    """Appends the list of available sub-agents to a system prompt.

    Args:
        system_prompt (str | None): Agent system prompt.
        subagents (list[Agent]): Sub-agents the agent may delegate to.

    Returns:
        str | None: Prompt with the catalog, or the original prompt without sub-agents.
    """
    if not subagents:
        return system_prompt
    lines = [
        "## Sub-agents",
        f"You can delegate a self-contained task to a sub-agent with the `{DELEGATE_TOOL}` tool. "
        "A sub-agent does not see this conversation: write a complete task with every detail "
        "it needs, and the result you expect. It returns only its final result. Delegate "
        "independent tasks in the same turn to run them in parallel. Use a sub-agent only "
        "when its description matches the task.",
    ]
    lines.extend(f"- {sub.name}: {sub.description or 'No description.'}" for sub in subagents)
    catalog = "\n".join(lines)
    return f"{system_prompt}\n\n{catalog}" if system_prompt else catalog
