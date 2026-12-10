"""Application configuration module for the Enterprise AI Agent Platform.

This module defines the central configuration settings using Pydantic Settings,
supporting environment variables, YAML/JSON configuration files, environment-specific
profiles (development, staging, production, testing), and secret management.
"""

import os
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Self

import yaml
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class EnvironmentType(StrEnum):
    """Enumeration of supported execution environments."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"


class Settings(BaseSettings):
    """Central configuration class loading settings from environment and config files.

    Attributes:
        app_name (str): Name of the application platform.
        environment (EnvironmentType): Current deployment environment mode.
        debug (bool): Flag indicating whether debug mode is enabled.
        api_v1_prefix (str): URL path prefix for API version 1.
        secret_key (SecretStr): Master secret key for encryption and session signing.
        database_url (SecretStr): Connection string for the primary relational database.
        config_file_path (Path | None): Optional path to a YAML configuration file.
    """

    app_name: str = Field(
        default="Enterprise AI Agent Platform",
        description="Name of the platform application",
    )
    environment: EnvironmentType = Field(
        default=EnvironmentType.DEVELOPMENT,
        description="Current deployment environment profile",
    )
    debug: bool = Field(
        default=False,
        description="Enable verbose debugging mode",
    )
    api_v1_prefix: str = Field(
        default="/api/v1",
        description="URL prefix for version 1 API endpoints",
    )
    secret_key: SecretStr = Field(
        default=SecretStr("insecure-default-change-in-production"),
        description="Secret key for security operations",
    )
    openai_api_key: SecretStr | None = Field(
        default=None,
        description="API key secret for OpenAI provider",
    )
    gemini_api_key: SecretStr | None = Field(
        default=None,
        description="API key secret for Google Gemini provider",
    )
    anthropic_api_key: SecretStr | None = Field(
        default=None,
        description="API key secret for Anthropic Claude provider",
    )
    mistral_api_key: SecretStr | None = Field(
        default=None,
        description="API key secret for Mistral AI provider",
    )
    groq_api_key: SecretStr | None = Field(
        default=None,
        description="API key secret for Groq provider",
    )
    openrouter_api_key: SecretStr | None = Field(
        default=None,
        description="API key secret for OpenRouter provider",
    )
    database_url: SecretStr = Field(
        default=SecretStr("sqlite:///./platform.db"),
        description="Database connection URI",
    )
    storage_backend: str = Field(
        default="local",
        description="Attachment storage backend ('local' for disk, 's3' for MinIO/AWS S3)",
    )
    s3_endpoint_url: str | None = Field(
        default=None,
        description="Custom S3-compatible endpoint URL (e.g., http://localhost:9000 for MinIO)",
    )
    s3_access_key_id: SecretStr | None = Field(
        default=None,
        description="Access key ID for S3 / MinIO object storage",
    )
    s3_secret_access_key: SecretStr | None = Field(
        default=None,
        description="Secret access key for S3 / MinIO object storage",
    )
    s3_bucket_name: str = Field(
        default="ai-platform-uploads",
        description="Target bucket name for S3 / MinIO object storage",
    )
    s3_region: str = Field(
        default="us-east-1",
        description="Region name for S3 / MinIO object storage",
    )
    s3_use_ssl: bool = Field(
        default=False,
        description="Whether to use TLS/SSL when connecting to the S3 endpoint",
    )
    auth_mode: Literal["local", "oidc", "hybrid"] = Field(
        default="local",
        description="Authentication mode ('local' email/password, 'oidc' SSO only, or 'hybrid')",
    )
    deployment_mode: Literal["saas", "self_hosted"] = Field(
        default="saas",
        description="Deployment profile ('saas' for multi-tenant cloud, 'self_hosted' for on-prem)",
    )
    allow_public_signup: bool = Field(
        default=True,
        description="Allow self-service registration after initial admin bootstrap",
    )
    jwt_algorithm: str = Field(
        default="HS256",
        description="Signing algorithm for JWT access tokens",
    )
    access_token_expire_minutes: int = Field(
        default=15,
        description="Lifetime of short-lived JWT access tokens in minutes",
    )
    refresh_token_expire_days: int = Field(
        default=14,
        description="Lifetime of rotating refresh tokens in days",
    )
    cookie_secure: bool = Field(
        default=False,
        description="Set Secure flag on HttpOnly auth cookies (enable in HTTPS production)",
    )
    redis_host: str = Field(
        default="localhost",
        description="Redis host for auth caching and rate limiting",
    )
    redis_port: int = Field(
        default=6379,
        description="Redis TCP port",
    )
    redis_url: SecretStr | None = Field(
        default=None,
        description="Optional full Redis connection URL overriding host and port",
    )
    rate_limit_enabled: bool = Field(
        default=True,
        description="Enable SlowAPI HTTP rate limiting on protected endpoints",
    )
    oidc_issuer_url: str | None = Field(
        default=None,
        description="Optional OIDC discovery issuer URL for enterprise SSO",
    )
    oidc_client_id: str | None = Field(
        default=None,
        description="Optional OIDC client ID",
    )
    oidc_client_secret: SecretStr | None = Field(
        default=None,
        description="Optional OIDC client secret",
    )
    oidc_redirect_uri: str | None = Field(
        default=None,
        description="Optional OIDC callback redirect URI",
    )
    backend_url: str = Field(
        default="http://localhost:8000",
        description="Public base URL of the backend API used for OAuth callbacks",
    )
    google_client_id: str | None = Field(
        default=None,
        description="Google OAuth2 client ID",
    )
    google_client_secret: SecretStr | None = Field(
        default=None,
        description="Google OAuth2 client secret",
    )
    github_client_id: str | None = Field(
        default=None,
        description="GitHub OAuth2 client ID",
    )
    github_client_secret: SecretStr | None = Field(
        default=None,
        description="GitHub OAuth2 client secret",
    )
    microsoft_client_id: str | None = Field(
        default=None,
        description="Microsoft Entra ID OAuth2 client ID",
    )
    microsoft_client_secret: SecretStr | None = Field(
        default=None,
        description="Microsoft Entra ID OAuth2 client secret",
    )
    microsoft_tenant_id: str = Field(
        default="common",
        description="Microsoft Entra tenant ID ('common', 'organizations', or tenant UUID)",
    )
    frontend_url: str = Field(
        default="http://localhost:3000",
        description="Base URL of the frontend application used in email links",
    )
    smtp_host: str | None = Field(
        default=None,
        description="SMTP server hostname (e.g., localhost for Mailpit, smtp.resend.com in prod)",
    )
    smtp_port: int = Field(
        default=1025,
        description="SMTP server TCP port",
    )
    smtp_user: str | None = Field(
        default=None,
        description="Optional SMTP authentication username",
    )
    smtp_password: SecretStr | None = Field(
        default=None,
        description="Optional SMTP authentication password",
    )
    smtp_from: str = Field(
        default="noreply@enterprise-ai.local",
        description="Default sender email address",
    )
    smtp_use_tls: bool = Field(
        default=False,
        description="Enable STARTTLS when connecting to SMTP",
    )
    model_gateway: Literal["native", "litellm"] = Field(
        default="native",
        description=(
            "How cloud models are called: 'native' (one LangChain integration per provider) "
            "or 'litellm' (one LiteLLM client for every provider, with retries and unified "
            "reasoning). Local and custom endpoints always use the OpenAI-compatible client."
        ),
    )
    model_num_retries: int = Field(
        default=2,
        ge=0,
        le=6,
        description="Retries on rate limits and provider outages with the LiteLLM gateway",
    )
    model_catalog_prices: bool = Field(
        default=True,
        description="Price calls with public list prices until a workspace sets its own",
    )
    tool_timeout_seconds: int = Field(
        default=120,
        ge=5,
        le=3600,
        description="Time limit of one tool call; a slower call fails and the agent adapts",
    )
    tavily_api_key: SecretStr | None = Field(
        default=None,
        description="Tavily API key for the live web_search builtin tool",
    )
    mcp_stdio_mode: Literal["disabled", "catalog", "unrestricted"] = Field(
        default="catalog",
        description=(
            "Local (stdio) MCP servers: 'disabled' (remote HTTP/SSE only), 'catalog' (approved "
            "servers pinned in the sandbox image, for SaaS) or 'unrestricted' (free commands by "
            "workspace admins, reserved for future self-hosted and desktop installs)"
        ),
    )
    telemetry_enabled: bool = Field(
        default=True,
        description="Record business spans (turns, LLM calls, tools) for the in-app trace view",
    )
    otel_service_name: str = Field(
        default="enterprise-ai-agent-platform",
        description="OpenTelemetry service.name resource attribute",
    )
    otel_exporter_otlp_endpoint: str | None = Field(
        default=None,
        description="Optional OTLP/HTTP collector base URL (e.g. http://localhost:4318) for external tools",
    )
    otel_exporter_otlp_headers: SecretStr | None = Field(
        default=None,
        description="Optional comma-separated 'key=value' headers sent with OTLP exports",
    )
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Ollama server URL used for local embeddings and vision when no provider URL is set",
    )
    knowledge_vision_language: str = Field(
        default="French",
        description="Language in which vision models write page descriptions",
    )
    knowledge_vision_cache_ttl_days: int = Field(
        default=30,
        ge=1,
        description="Days a cached page description is kept without being used",
    )
    knowledge_vision_concurrency: int = Field(
        default=2, ge=1, description="Maximum simultaneous vision calls per ingestion"
    )
    knowledge_max_visual_pages: int = Field(
        default=50, ge=0, description="Maximum PDF pages sent to the vision model per document"
    )
    knowledge_image_area_ratio: float = Field(
        default=0.08,
        gt=0,
        le=1,
        description="Minimum share of the page an embedded image must cover to count as visual",
    )
    knowledge_min_vector_paths: int = Field(
        default=30, ge=1, description="Vector drawing count above which a page likely holds a chart"
    )
    knowledge_vector_area_ratio: float = Field(
        default=0.08,
        gt=0,
        le=1,
        description="Minimum share of the page covered by vector paths for the chart signal",
    )
    knowledge_scanned_text_chars: int = Field(
        default=50,
        ge=0,
        description="Below this many extractable characters a page counts as scanned",
    )
    knowledge_detection_dry_run: bool = Field(
        default=False,
        description="Detect and log visual pages without calling the vision model (threshold calibration)",
    )
    knowledge_chunk_tokens: int = Field(
        default=800, ge=100, description="Target chunk size in tokens"
    )
    knowledge_chunk_overlap_tokens: int = Field(
        default=100, ge=0, description="Overlap between consecutive chunks of continuous text"
    )
    knowledge_table_rows_per_chunk: int = Field(
        default=20, ge=1, description="Spreadsheet rows grouped into one embedded chunk"
    )
    knowledge_max_embedded_rows: int = Field(
        default=5000, ge=0, description="Spreadsheet row count above which rows are not embedded"
    )
    knowledge_markdown_min_section_tokens: int = Field(
        default=50, ge=0, description="Markdown sections smaller than this merge with their sibling"
    )
    knowledge_search_top_k: int = Field(
        default=6, ge=1, le=50, description="Default number of chunks returned by knowledge search"
    )
    knowledge_max_upload_bytes: int = Field(
        default=25 * 1024 * 1024, ge=1, description="Maximum size of one knowledge base file"
    )
    knowledge_embedding_batch_size: int = Field(
        default=50, ge=1, description="Chunks embedded per provider request"
    )
    config_file_path: Path | None = Field(
        default=None,
        description="Path to external YAML/JSON configuration file",
    )

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @classmethod
    def load_from_yaml(cls, yaml_path: Path) -> Self:
        """Loads configuration from a YAML file and overrides default settings.

        Args:
            yaml_path (Path): Path to the target YAML configuration file.

        Returns:
            Self: Instantiated settings object populated with YAML parameters.

        Raises:
            FileNotFoundError: If the specified YAML file path does not exist.
            ValueError: If the YAML content cannot be parsed into valid settings.
        """
        # [Validation] Ensure target configuration file exists before attempting to read
        if not yaml_path.exists():
            raise FileNotFoundError(f"Configuration file not found at: {yaml_path}")

        try:
            with open(yaml_path, encoding="utf-8") as file:
                yaml_data: dict[str, Any] = yaml.safe_load(file) or {}

            # [Parsing] Inject configuration file path into settings payload
            yaml_data["config_file_path"] = yaml_path
            return cls(**yaml_data)
        except yaml.YAMLError as exc:
            # [Resilience] Wrap YAML parsing errors into domain-friendly ValueError
            raise ValueError(f"Failed to parse YAML configuration file: {exc}") from exc


_ENV_FILES: tuple[str, ...] = (".env", "../.env")
_cached: tuple[tuple[Any, ...], Settings] | None = None


def _settings_source_key() -> tuple[Any, ...]:
    """Fingerprints what settings are read from: process environment and ``.env`` files.

    Returns:
        tuple[Any, ...]: Changes whenever a variable or an env file changes.
    """
    mtimes = tuple(
        os.stat(path).st_mtime_ns if os.path.exists(path) else None for path in _ENV_FILES
    )
    return (hash(frozenset(os.environ.items())), mtimes)


def get_settings() -> Settings:
    """Returns the application settings, rebuilt only when their sources change.

    Building ``Settings`` reads the env files and validates every field; it was done on each
    call, many times per request.

    Returns:
        Settings: Current settings.
    """
    global _cached
    key = _settings_source_key()
    # [Performance] Same environment and env files: reuse the validated settings
    if _cached is None or _cached[0] != key:
        _cached = (key, Settings())
    return _cached[1]
