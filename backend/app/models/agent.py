"""Pydantic v2 schemas and validation contracts for Agent specifications.

This module defines the canonical domain models representing an Enterprise AI Agent specification,
including model hyper-parameters, tool bindings, knowledge base connectors, and governance policies.
"""

from datetime import datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

AgentVisibility = Literal["private", "groups", "shared", "workspace_public"]
AgentKind = Literal["agent", "subagent"]


class AgentRunLimits(BaseModel):
    """Budget of one chat agent run; the run stops gracefully when a limit is reached.

    Attributes:
        max_steps (int): Maximum tool-calling rounds.
        max_tokens (int | None): Maximum tokens (prompt and completion) over the whole run;
            None for no token limit.
        timeout_seconds (int): Wall-clock limit of the run.
    """

    model_config = ConfigDict(extra="ignore")

    max_steps: int = Field(default=20, ge=1, le=50, description="Maximum tool-calling rounds")
    max_tokens: int | None = Field(
        default=None, ge=1000, le=10_000_000, description="Token budget of the whole run"
    )
    timeout_seconds: int = Field(
        default=600, ge=30, le=3600, description="Wall-clock limit of the run"
    )


class SubagentSettings(BaseModel):
    """Run limits and expected output of a sub-agent.

    Attributes:
        max_steps (int): Maximum tool-calling rounds per delegated task.
        timeout_seconds (int): Wall-clock limit of one delegated task.
        output_format (str): How the sub-agent must shape its final result.
    """

    model_config = ConfigDict(extra="ignore")

    max_steps: int = Field(default=8, ge=1, le=25, description="Maximum tool-calling rounds")
    timeout_seconds: int = Field(
        default=180, ge=10, le=600, description="Wall-clock limit of one delegated task"
    )
    output_format: str = Field(
        default="", max_length=2000, description="How the final result must be shaped"
    )


class ModelSpec(BaseModel):
    """Specification configuration for an agent's underlying foundational model.

    Attributes:
        provider_id (str): Unique provider identifier (e.g., 'openai', 'groq', 'anthropic').
        model_name (str): Identifier of the specific model version (e.g., 'llama-3.3-70b-versatile').
        temperature (float): Sampling temperature between 0.0 and 1.0. Defaults to 0.7.
        max_tokens (int | None): Optional ceiling on generation tokens. Defaults to None.
        base_url (str | None): Optional custom API endpoint base URL.
        api_key (str | None): Optional plaintext API key (encrypted at persistence boundary).
    """

    model_config = ConfigDict(extra="ignore")

    provider_id: str = Field(default="groq", description="Foundational LLM provider identifier")
    model_name: str = Field(..., min_length=1, description="Target foundational model name")
    temperature: float = Field(
        default=0.7, ge=0.0, le=2.0, description="Sampling temperature parameter"
    )
    max_tokens: int | None = Field(
        default=None, gt=0, description="Maximum tokens allowed for model generation"
    )
    enable_reasoning: bool = Field(
        default=False,
        description="Whether to request native reasoning/thinking tokens from the provider",
    )
    reasoning_effort: Literal["low", "medium", "high"] = Field(
        default="medium",
        description="Default reasoning depth when native reasoning is enabled",
    )
    base_url: str | None = Field(
        default=None, max_length=255, description="Custom base URL endpoint for provider"
    )
    api_key: str | None = Field(
        default=None, description="Plaintext provider API key to encrypt at rest"
    )


class KnowledgeSource(BaseModel):
    """Configuration for an attached knowledge base or external data source.

    Attributes:
        id (str): Unique identifier for this knowledge source binding.
        name (str): Human-readable title of the knowledge base.
        type (Literal["documents", "database", "external_rag", "custom"]): Category of data source.
        rag_agent_id (str | None): Optional ID of a dedicated RAG agent used to query this knowledge.
        config (dict[str, Any]): Connection and indexing parameters (collection, paths, top_k, etc.).
    """

    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: str(uuid4()), description="Knowledge binding UUID")
    name: str = Field(
        ..., min_length=1, max_length=100, description="Display title of the knowledge base"
    )
    type: Literal["documents", "database", "external_rag", "custom"] = Field(
        default="documents", description="Underlying knowledge base modality"
    )
    rag_agent_id: str | None = Field(
        default=None, description="Dedicated RAG agent ID delegated to retrieve knowledge context"
    )
    config: dict[str, Any] = Field(
        default_factory=dict, description="Custom parameters, index names, or database credentials"
    )


class ToolSpec(BaseModel):
    """Specification for an external tool, function, or MCP server bound to an agent.

    Attributes:
        name (str): Unique identifier or function name of the tool.
        description (str | None): Semantic description of the tool used for LLM tool selection.
        type (Literal["builtin", "mcp", "api", "custom"]): Modality of the tool integration.
        config (dict[str, Any]): Execution metadata, server URLs, or parameter schemas.
    """

    model_config = ConfigDict(extra="ignore")

    name: str = Field(..., min_length=1, max_length=100, description="Identifier name of the tool")
    description: str | None = Field(
        default=None, max_length=255, description="Tool description explaining when to call it"
    )
    type: Literal["builtin", "mcp", "api", "custom"] = Field(
        default="builtin", description="Tool execution modality"
    )
    config: dict[str, Any] = Field(
        default_factory=dict, description="Tool configuration dictionary"
    )


class AgentCreate(BaseModel):
    """Payload schema for registering a new Enterprise AI Agent.

    Attributes:
        name (str): Display title of the agent.
        description (str | None): Summary of the agent's specialization and responsibilities.
        instructions (str): Core behavioral instructions and prompt persona.
        model (ModelSpec): LLM provider and generation hyper-parameters.
        tools (list[dict[str, Any]]): Extensible array of tool specifications or MCP bindings.
        knowledge (list[KnowledgeSource]): Knowledge bases accessible by retrieval agents.
        policies (dict[str, Any] | list[dict[str, Any]]): Governance and safety guardrail policies.
        avatar (str | None): UI avatar identifier.
        is_default (bool): Whether this agent serves as the default for new sessions.
        skill_ids (list[str]): Workspace skills the agent may load on demand.
        kind (AgentKind): ``agent`` for chat agents, ``subagent`` for delegated workers.
        subagent_ids (list[str]): Sub-agents a chat agent may delegate tasks to.
        subagent_settings (SubagentSettings | None): Run limits of a sub-agent.
        run_limits (AgentRunLimits | None): Run budget of a chat agent.
    """

    model_config = ConfigDict(extra="ignore")

    name: str = Field(..., min_length=1, max_length=100, description="Display name of the agent")
    description: str | None = Field(
        default=None, max_length=255, description="Summary of the agent's specialty"
    )
    instructions: str = Field(
        default="", description="Primary prompt instructions and behavioral persona"
    )
    model: ModelSpec = Field(..., description="Foundational model configuration and credentials")
    provider_config_id: str | None = Field(
        default=None,
        description="Optional WorkspaceProviderConfig UUID (used to disambiguate multiple custom providers)",
    )
    tools: list[dict[str, Any]] = Field(
        default_factory=list, description="Array of executable tools or MCP server configurations"
    )
    knowledge: list[KnowledgeSource] = Field(
        default_factory=list, description="Bound knowledge bases queried by RAG agents"
    )
    policies: dict[str, Any] | list[dict[str, Any]] = Field(
        default_factory=dict, description="Flexible governance, DLP, and safety policies"
    )
    avatar: str | None = Field(
        default="Bot", max_length=50, description="Avatar icon key for frontend UI display"
    )
    is_default: bool = Field(
        default=False, description="Flag indicating if this agent is the workspace default"
    )
    visibility: AgentVisibility = Field(
        default="private",
        description="Sharing scope within the workspace ('private', 'shared', 'groups', or 'workspace_public')",
    )
    shared_group_ids: list[str] = Field(
        default_factory=list,
        description="Workspace group UUIDs granted access when visibility is 'shared' or 'groups'",
    )
    shared_user_ids: list[str] = Field(
        default_factory=list,
        description="Individual workspace member user UUIDs granted access when visibility is 'shared'",
    )
    skill_ids: list[str] = Field(
        default_factory=list,
        description="Workspace skill UUIDs the agent may load on demand",
    )
    kind: AgentKind = Field(default="agent", description="Chat agent or delegated sub-agent")
    subagent_ids: list[str] = Field(
        default_factory=list,
        description="Sub-agent UUIDs a chat agent may delegate tasks to",
    )
    subagent_settings: SubagentSettings | None = Field(
        default=None, description="Run limits and output format of a sub-agent"
    )
    run_limits: AgentRunLimits | None = Field(
        default=None, description="Budget of a chat agent run; platform defaults when omitted"
    )


class AgentUpdate(BaseModel):
    """Payload schema for partially updating an existing Enterprise AI Agent.

    Attributes:
        name (str | None): Updated agent title.
        description (str | None): Updated summary.
        instructions (str | None): Updated behavioral instructions.
        model (ModelSpec | None): Updated model configuration.
        tools (list[dict[str, Any]] | None): Updated tools list.
        knowledge (list[KnowledgeSource] | None): Updated knowledge bases.
        policies (dict[str, Any] | list[dict[str, Any]] | None): Updated safety policies.
        avatar (str | None): Updated avatar key.
        is_default (bool | None): Updated default status flag.
        skill_ids (list[str] | None): Updated skills; omitted keeps the current ones.
        subagent_ids (list[str] | None): Updated sub-agents; omitted keeps the current ones.
        subagent_settings (SubagentSettings | None): Updated sub-agent run limits.
        run_limits (AgentRunLimits | None): Updated chat agent run budget.
    """

    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    instructions: str | None = Field(default=None)
    model: ModelSpec | None = None
    provider_config_id: str | None = None
    tools: list[dict[str, Any]] | None = None
    knowledge: list[KnowledgeSource] | None = None
    policies: dict[str, Any] | list[dict[str, Any]] | None = None
    avatar: str | None = Field(default=None, max_length=50)
    is_default: bool | None = None
    visibility: AgentVisibility | None = None
    shared_group_ids: list[str] | None = None
    shared_user_ids: list[str] | None = None
    skill_ids: list[str] | None = None
    subagent_ids: list[str] | None = None
    subagent_settings: SubagentSettings | None = None
    run_limits: AgentRunLimits | None = None


class AgentResponse(BaseModel):
    """Public schema representing a persisted Enterprise AI Agent with masked credentials.

    Attributes:
        id (str): Primary key UUID string identifier.
        name (str): Agent display title.
        description (str | None): Specialty summary.
        instructions (str): Persona instructions.
        model (ModelSpec): Model configuration with masked API key.
        tools (list[dict[str, Any]]): Bound tools and MCP integrations.
        knowledge (list[KnowledgeSource]): Connected knowledge bases.
        policies (dict[str, Any] | list[dict[str, Any]]): Governance guardrails.
        avatar (str | None): UI avatar icon.
        is_default (bool): Default agent indicator.
        skill_ids (list[str]): Skills the agent may load.
        kind (AgentKind): Chat agent or delegated sub-agent.
        subagent_ids (list[str]): Sub-agents the agent may delegate to.
        subagent_settings (SubagentSettings | None): Run limits, for sub-agents only.
        run_limits (AgentRunLimits): Run budget of a chat agent.
        has_api_key (bool): Boolean indicator denoting if an encrypted API key is stored.
        active_version_id (str | None): Published version served to chat traffic; None while
            the agent was never published (its draft is served).
        active_version_number (int | None): Number of that version.
        has_unpublished_changes (bool): Whether the draft differs from the active version.
        created_at (datetime): Entity creation timestamp.
        updated_at (datetime): Entity last modification timestamp.
    """

    model_config = ConfigDict(from_attributes=True)

    id: str
    created_by: str | None = None
    created_by_name: str | None = None
    created_by_email: str | None = None
    name: str
    description: str | None
    instructions: str
    model: ModelSpec
    provider_config_id: str | None = None
    tools: list[dict[str, Any]] = Field(default_factory=list)
    knowledge: list[KnowledgeSource] = Field(default_factory=list)
    policies: dict[str, Any] | list[dict[str, Any]] = Field(default_factory=dict)
    avatar: str | None
    is_default: bool
    visibility: AgentVisibility = "private"
    shared_group_ids: list[str] = Field(default_factory=list)
    shared_user_ids: list[str] = Field(default_factory=list)
    skill_ids: list[str] = Field(default_factory=list)
    kind: AgentKind = "agent"
    subagent_ids: list[str] = Field(default_factory=list)
    subagent_settings: SubagentSettings | None = None
    run_limits: AgentRunLimits = Field(default_factory=AgentRunLimits)
    has_api_key: bool
    active_version_id: str | None = None
    active_version_number: int | None = None
    has_unpublished_changes: bool = False
    created_at: datetime
    updated_at: datetime
