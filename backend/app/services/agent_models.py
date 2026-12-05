"""Resolves the model provider and credentials an agent runs on.

Shared by chat turns and delegated sub-agent runs, so both use the same credential precedence:
the agent's own key and endpoint first, then the workspace provider configuration.
"""

import json
from dataclasses import dataclass
from typing import Literal, cast

from sqlalchemy.orm import Session

from app.core.security import decrypt_api_key
from app.models.entities import Agent, WorkspaceProviderConfig
from app.providers.llm.base import ModelConfig, ModelProvider
from app.providers.llm.langchain_provider import ProviderAdapterRegistry


@dataclass(frozen=True)
class AgentModel:
    """A ready-to-use provider for an agent, with what usage attribution needs.

    Attributes:
        provider (ModelProvider): Instantiated model provider.
        provider_config (WorkspaceProviderConfig | None): Workspace configuration whose
            credentials were used, or None with environment credentials only.
    """

    provider: ModelProvider
    provider_config: WorkspaceProviderConfig | None


def find_provider_config(
    db: Session,
    workspace_id: str,
    provider_name: str,
    agent: Agent | None,
) -> WorkspaceProviderConfig | None:
    """Finds the workspace provider configuration a turn runs on.

    Single source of truth shared by credential resolution and usage attribution, so the
    configuration billed is always the one whose credentials were used.

    Args:
        db (Session): Database session.
        workspace_id (str): Active workspace UUID.
        provider_name (str): Requested provider adapter identifier.
        agent (Agent | None): Executing agent, whose bound configuration wins when set.

    Returns:
        WorkspaceProviderConfig | None: Matching configuration, or None when the provider is
        used with environment credentials only.
    """
    # [Workspace Models Fallback] Prefer the exact provider_config_id when bound (multi-custom), else match provider_id
    if agent and agent.provider_config_id:
        bound = (
            db.query(WorkspaceProviderConfig)
            .filter(
                WorkspaceProviderConfig.id == agent.provider_config_id,
                WorkspaceProviderConfig.workspace_id == workspace_id,
            )
            .first()
        )
        if bound:
            return bound
    return (
        db.query(WorkspaceProviderConfig)
        .filter(
            WorkspaceProviderConfig.workspace_id == workspace_id,
            WorkspaceProviderConfig.provider_id == provider_name.lower().strip(),
        )
        .first()
    )


def _decrypt_headers(provider_config: WorkspaceProviderConfig) -> dict[str, str]:
    """Reads the custom gateway headers of a provider configuration.

    Args:
        provider_config (WorkspaceProviderConfig): Workspace provider configuration.

    Returns:
        dict[str, str]: Headers, empty when none are stored or they cannot be parsed.
    """
    raw = (
        decrypt_api_key(provider_config.custom_headers_encrypted)
        if provider_config.custom_headers_encrypted
        else None
    )
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(key): str(value) for key, value in parsed.items() if str(key).strip()}


def build_agent_model(db: Session, agent: Agent, system_instruction: str | None) -> AgentModel:
    """Builds the provider an agent runs on, from its own settings and the workspace's.

    Args:
        db (Session): Database session.
        agent (Agent): Agent whose model, key and endpoint are used.
        system_instruction (str | None): System prompt of the run.

    Returns:
        AgentModel: Provider and the workspace configuration it uses.
    """
    provider_config = (
        find_provider_config(db, agent.workspace_id, agent.provider_id, agent)
        if agent.workspace_id
        else None
    )
    api_key = decrypt_api_key(agent.api_key_encrypted) if agent.api_key_encrypted else None
    base_url = agent.base_url
    headers: dict[str, str] = {}
    if provider_config is not None:
        if not api_key and provider_config.api_key_encrypted:
            api_key = decrypt_api_key(provider_config.api_key_encrypted)
        base_url = base_url or provider_config.base_url
        headers = _decrypt_headers(provider_config)
    effort = (
        agent.reasoning_effort if agent.reasoning_effort in ("low", "medium", "high") else "medium"
    )
    config = ModelConfig(
        provider_id=agent.provider_id,
        model_name=agent.model_name,
        temperature=agent.temperature,
        max_tokens=agent.max_tokens,
        enable_reasoning=agent.enable_reasoning,
        reasoning_effort=cast(Literal["low", "medium", "high"], effort),
        system_prompt=system_instruction,
        base_url=base_url,
        api_key=api_key,
        provider_params={"default_headers": headers} if headers else {},
    )
    return AgentModel(
        provider=ProviderAdapterRegistry.get_provider(config),
        provider_config=provider_config,
    )
