/**
 * Data contracts and schemas for Enterprise AI Agents catalog.
 */

export type ReasoningEffort = "low" | "medium" | "high";
export type AgentVisibility = "private" | "groups" | "shared" | "workspace_public";
/** Chat agents talk to users; sub-agents only run tasks delegated by chat agents. */
export type AgentKind = "agent" | "subagent";

/** Run limits and expected output of a sub-agent. */
export interface SubagentSettings {
  max_steps: number;
  timeout_seconds: number;
  output_format: string;
}

/** Budget of one chat agent run; the run ends gracefully at the first limit reached. */
export interface AgentRunLimits {
  max_steps: number;
  /** Tokens over the whole run; null for no token limit. */
  max_tokens: number | null;
  timeout_seconds: number;
}

export const DEFAULT_RUN_LIMITS: AgentRunLimits = {
  max_steps: 20,
  max_tokens: null,
  timeout_seconds: 600,
};

export const DEFAULT_SUBAGENT_SETTINGS: SubagentSettings = {
  max_steps: 8,
  timeout_seconds: 180,
  output_format: "",
};

export interface ModelSpec {
  provider_id: string;
  model_name: string;
  temperature: number;
  max_tokens?: number | null;
  enable_reasoning?: boolean;
  reasoning_effort?: ReasoningEffort;
  base_url?: string | null;
  api_key?: string | null;
}

export interface KnowledgeSource {
  id?: string;
  name: string;
  type: "documents" | "database" | "external_rag" | "custom";
  rag_agent_id?: string | null;
  config?: Record<string, unknown>;
}

export interface ToolSpec {
  name: string;
  description?: string | null;
  type?: "builtin" | "mcp" | "api" | "custom";
  config?: Record<string, unknown>;
}

export interface Agent {
  id: string;
  created_by?: string | null;
  created_by_name?: string | null;
  created_by_email?: string | null;
  name: string;
  description?: string | null;
  avatar?: string | null;
  instructions: string;
  model: ModelSpec;
  provider_config_id?: string | null;
  // Optional convenience aliases for UI components
  provider_id?: string;
  model_name?: string;
  temperature?: number;
  enable_reasoning?: boolean;
  reasoning_effort?: ReasoningEffort;
  system_prompt?: string | null;
  masked_api_key?: string | null;
  base_url?: string | null;
  tools: Array<Record<string, unknown>>;
  knowledge: Array<KnowledgeSource>;
  policies: Record<string, unknown> | Array<Record<string, unknown>>;
  is_default: boolean;
  visibility?: AgentVisibility;
  shared_group_ids?: string[];
  shared_user_ids?: string[];
  /** Workspace skills the agent may load on demand. */
  skill_ids?: string[];
  kind?: AgentKind;
  /** Sub-agents a chat agent may delegate tasks to. */
  subagent_ids?: string[];
  /** Run limits, set for sub-agents only. */
  subagent_settings?: SubagentSettings | null;
  run_limits?: AgentRunLimits;
  has_api_key?: boolean;
  /** Published version served to chat; null while the agent runs its draft. */
  active_version_id?: string | null;
  active_version_number?: number | null;
  /** Whether the draft differs from the active version. */
  has_unpublished_changes?: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentCreatePayload {
  kind?: AgentKind;
  name: string;
  description?: string | null;
  avatar?: string | null;
  instructions: string;
  model: ModelSpec;
  provider_config_id?: string | null;
  tools?: Array<Record<string, unknown>>;
  knowledge?: Array<KnowledgeSource>;
  policies?: Record<string, unknown> | Array<Record<string, unknown>>;
  is_default?: boolean;
  visibility?: AgentVisibility;
  shared_group_ids?: string[];
  shared_user_ids?: string[];
  skill_ids?: string[];
  subagent_ids?: string[];
  subagent_settings?: SubagentSettings | null;
  run_limits?: AgentRunLimits;
}

export interface AgentUpdatePayload {
  name?: string;
  description?: string | null;
  avatar?: string | null;
  instructions?: string;
  model?: Partial<ModelSpec>;
  provider_config_id?: string | null;
  tools?: Array<Record<string, unknown>>;
  knowledge?: Array<KnowledgeSource>;
  policies?: Record<string, unknown> | Array<Record<string, unknown>>;
  is_default?: boolean;
  visibility?: AgentVisibility;
  shared_group_ids?: string[];
  shared_user_ids?: string[];
  skill_ids?: string[];
  subagent_ids?: string[];
  subagent_settings?: SubagentSettings | null;
  run_limits?: AgentRunLimits;
}

// [Compatibility Aliases]
export type Assistant = Agent;
export type AssistantCreatePayload = AgentCreatePayload;
export type AssistantUpdatePayload = AgentUpdatePayload;

export interface EmbeddingModelEntry {
  name: string;
  dimension: number;
}

export interface WorkspaceProviderConfigDto {
  id: string;
  provider_id: string;
  custom_name?: string | null;
  /** Chat models, offered in the agent model picker. */
  models: string[];
  /** Embedding models, offered for agent knowledge bases only. */
  embedding_models: EmbeddingModelEntry[];
  base_url?: string | null;
  has_api_key: boolean;
  masked_api_key?: string | null;
  custom_header_keys?: string[];
  updated_at: string;
}

export interface ProviderConfigUpsertPayload {
  custom_name?: string | null;
  models: string[];
  /** Embedding model names; new ones are tested on save. */
  embedding_models?: string[];
  base_url?: string | null;
  api_key?: string;
  custom_headers?: Record<string, string>;
}

export interface ProviderTestPayload {
  provider_id: string;
  config_id?: string | null;
  model_name: string;
  base_url?: string | null;
  api_key?: string;
  custom_headers?: Record<string, string>;
}

export interface ProviderTestResponse {
  ok: boolean;
  latency_ms: number;
  message: string;
}
