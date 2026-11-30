/**
 * Data contracts and schemas for Enterprise AI Agents catalog.
 */

export type ReasoningEffort = "low" | "medium" | "high";
export type AgentVisibility = "private" | "groups" | "shared" | "workspace_public";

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
  has_api_key?: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentCreatePayload {
  name: string;
  description?: string | null;
  avatar?: string | null;
  instructions: string;
  model: ModelSpec;
  tools?: Array<Record<string, unknown>>;
  knowledge?: Array<KnowledgeSource>;
  policies?: Record<string, unknown> | Array<Record<string, unknown>>;
  is_default?: boolean;
  visibility?: AgentVisibility;
  shared_group_ids?: string[];
  shared_user_ids?: string[];
}

export interface AgentUpdatePayload {
  name?: string;
  description?: string | null;
  avatar?: string | null;
  instructions?: string;
  model?: Partial<ModelSpec>;
  tools?: Array<Record<string, unknown>>;
  knowledge?: Array<KnowledgeSource>;
  policies?: Record<string, unknown> | Array<Record<string, unknown>>;
  is_default?: boolean;
  visibility?: AgentVisibility;
  shared_group_ids?: string[];
  shared_user_ids?: string[];
}

// [Compatibility Aliases]
export type Assistant = Agent;
export type AssistantCreatePayload = AgentCreatePayload;
export type AssistantUpdatePayload = AgentUpdatePayload;
