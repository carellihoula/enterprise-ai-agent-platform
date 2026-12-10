/**
 * Agent versioning: published, immutable snapshots of an agent configuration.
 */

/** Usage of one version, from its runs and LLM calls. */
export interface AgentVersionMetrics {
  runs: number;
  conversations: number;
  failed_runs: number;
  /** Cost of the agent's own LLM calls; sub-agent calls are billed to the sub-agent. */
  cost_usd: number;
}

/** One published version in the history list. */
export interface AgentVersionSummary {
  id: string;
  number: number;
  note: string | null;
  created_at: string;
  created_by_name: string | null;
  content_hash: string;
  is_active: boolean;
  metrics: AgentVersionMetrics;
}

/** Version history of an agent with its publication state. */
export interface AgentVersionList {
  active_version_id: string | null;
  active_version_number: number | null;
  has_unpublished_changes: boolean;
  versions: AgentVersionSummary[];
}

export interface AgentVersionSkill {
  name: string;
  description: string;
  content_hash: string;
}

export interface AgentVersionSubagent {
  id: string;
  name: string;
  version_id: string | null;
  number: number | null;
}

/** Full configuration of a version, or of the draft when `id` is null. */
export interface AgentVersionDetail {
  id: string | null;
  number: number | null;
  note: string | null;
  created_at: string | null;
  created_by_name: string | null;
  content_hash: string | null;
  config: Record<string, unknown>;
  skills: AgentVersionSkill[];
  subagents: AgentVersionSubagent[];
}

export interface AgentVersionRestoreResult {
  restored_number: number;
  warnings: string[];
}

/** Reference accepted by the API: a version UUID, a number, or the draft. */
export const DRAFT_REF = "draft";
