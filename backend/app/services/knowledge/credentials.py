"""Credentials of knowledge models (embeddings and vision), owned by the workspace.

A model registered in the Knowledge (RAG) page either reuses a provider configuration from
Models (same key the workspace uses for chat, so a key rotation there applies here too) or
carries its own encrypted key and endpoint. Hosted providers are never called without a key
from the workspace: the platform's own environment keys are not a fallback, so the platform
never pays for a customer's indexing.
"""

import json
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.security import decrypt_api_key
from app.models.entities import WorkspaceProviderConfig

# [Who Pays] Hosted providers bill per call, so a workspace key is mandatory for them
KEYED_PROVIDERS: frozenset[str] = frozenset(
    {"gemini", "openai", "mistral", "anthropic", "groq", "openrouter"}
)
_PROVIDER_ALIASES: dict[str, str] = {
    "google": "gemini",
    "mistralai": "mistral",
    "claude": "anthropic",
}


class KnowledgeConfigError(ValueError):
    """Raised when a knowledge model cannot run because of missing or invalid configuration."""


@dataclass(frozen=True)
class ResolvedCredentials:
    """Key and endpoint a knowledge model calls its provider with.

    Attributes:
        api_key (str | None): API key, if any.
        base_url (str | None): Endpoint URL, if any.
        headers (tuple[tuple[str, str], ...]): Extra HTTP headers of custom gateways.
        provider_config_id (str | None): Models configuration used, for usage pricing.
    """

    api_key: str | None
    base_url: str | None
    headers: tuple[tuple[str, str], ...] = ()
    provider_config_id: str | None = None


def normalize_provider_id(provider_id: str) -> str:
    """Maps provider id variants to one canonical id.

    Args:
        provider_id (str): Provider id as stored (``google``, ``mistralai``, ...).

    Returns:
        str: Canonical id (``gemini``, ``mistral``, ...).
    """
    clean = provider_id.lower().strip()
    return _PROVIDER_ALIASES.get(clean, clean)


def decrypt_headers(config: WorkspaceProviderConfig) -> tuple[tuple[str, str], ...]:
    """Decrypts the custom HTTP headers of a provider configuration.

    Args:
        config (WorkspaceProviderConfig): Provider configuration.

    Returns:
        tuple[tuple[str, str], ...]: Header pairs, empty when none are set.
    """
    raw = (
        decrypt_api_key(config.custom_headers_encrypted)
        if config.custom_headers_encrypted
        else None
    )
    if not raw:
        return ()
    try:
        parsed = json.loads(raw)
    except ValueError:
        return ()
    if not isinstance(parsed, dict):
        return ()
    return tuple(sorted((str(k), str(v)) for k, v in parsed.items() if str(k).strip()))


def models_configs_for(
    db: Session, workspace_id: str, provider_id: str
) -> list[WorkspaceProviderConfig]:
    """Lists the Models configurations of a provider in a workspace.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace UUID.
        provider_id (str): Canonical provider id.

    Returns:
        list[WorkspaceProviderConfig]: Matching configurations.
    """
    rows = (
        db.query(WorkspaceProviderConfig)
        .filter(WorkspaceProviderConfig.workspace_id == workspace_id)
        .all()
    )
    return [row for row in rows if normalize_provider_id(row.provider_id) == provider_id]


def resolve_credentials(
    db: Session,
    workspace_id: str,
    provider_id: str,
    provider_config_id: str | None,
    api_key_encrypted: str | None,
    base_url: str | None,
) -> ResolvedCredentials:
    """Resolves the key and endpoint of a knowledge model.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace UUID; configurations of other workspaces are never used.
        provider_id (str): Canonical provider id of the model.
        provider_config_id (str | None): Models configuration to reuse, if any.
        api_key_encrypted (str | None): Own encrypted key, used when not reusing Models.
        base_url (str | None): Own endpoint URL, used when not reusing Models.

    Returns:
        ResolvedCredentials: Key, endpoint and headers.

    Raises:
        KnowledgeConfigError: If the reused configuration is gone or mismatched, or a hosted
            provider has no key.
    """
    if provider_config_id:
        config = (
            db.query(WorkspaceProviderConfig)
            .filter(
                WorkspaceProviderConfig.id == provider_config_id,
                WorkspaceProviderConfig.workspace_id == workspace_id,
            )
            .first()
        )
        if config is None:
            raise KnowledgeConfigError(
                "The Models configuration this model reuses no longer exists. Update the model "
                "in Knowledge (RAG)."
            )
        if normalize_provider_id(config.provider_id) != provider_id:
            raise KnowledgeConfigError("The reused Models configuration is for another provider.")
        credentials = ResolvedCredentials(
            api_key=decrypt_api_key(config.api_key_encrypted) if config.api_key_encrypted else None,
            base_url=config.base_url,
            headers=decrypt_headers(config),
            provider_config_id=config.id,
        )
        label = config.custom_name or config.provider_id
    else:
        credentials = ResolvedCredentials(
            api_key=decrypt_api_key(api_key_encrypted) if api_key_encrypted else None,
            base_url=base_url,
        )
        label = provider_id
    if provider_id in KEYED_PROVIDERS and not credentials.api_key:
        raise KnowledgeConfigError(f"No API key is available for {label}.")
    return credentials
