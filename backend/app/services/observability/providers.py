"""Helpers identifying workspace provider configurations for usage attribution.

A provider configuration is identified by its UUID (stable across renames) and shown to
users by its display name: the custom name for custom providers, the adapter identifier
(``openai``, ``gemini``...) otherwise.
"""

from app.models.entities import WorkspaceProviderConfig


def provider_display_name(config: WorkspaceProviderConfig) -> str:
    """Returns the human-readable name of a provider configuration.

    Args:
        config (WorkspaceProviderConfig): Workspace provider configuration.

    Returns:
        str: Custom name when set, otherwise the provider adapter identifier.
    """
    custom = (config.custom_name or "").strip()
    return custom or config.provider_id
