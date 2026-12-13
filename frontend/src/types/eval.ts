/**
 * Types of the evaluation API: golden datasets, criteria, runs, attempts and comparisons.
 */

import type { ToolExecutionBadge } from "@/types/chat";

export type OutputCriterionType =
  | "contains"
  | "not_contains"
  | "regex"
  | "json_valid"
  | "min_urls"
  | "max_length";
export type TrajectoryCriterionType =
  | "max_steps"
  | "no_failed_tools"
  | "max_cost_usd"
  | "max_latency_seconds";
export type JudgeCriterionType = "judge_rubric" | "judge_reference" | "judge_groundedness";
export type CriterionType = OutputCriterionType | TrajectoryCriterionType | JudgeCriterionType;

export interface EvalCriterion {
  id?: string;
  type: CriterionType;
  name: string;
  value?: string | number | null;
}

export interface EvalCaseChecks {
  must_contain: string[];
  must_not_contain: string[];
  expected_tools: string[];
  forbidden_tools: string[];
  expected_subagents: string[];
  max_steps: number | null;
}

export type EvalCaseSource = "manual" | "import" | "playground" | "trace";

export interface EvalCaseInput {
  input: string;
  expected_output?: string | null;
  checks?: Partial<EvalCaseChecks>;
  tags?: string[];
  source?: EvalCaseSource;
}

export interface EvalCase {
  id: string;
  position: number;
  input: string;
  expected_output: string | null;
  checks: EvalCaseChecks;
  tags: string[];
  source: EvalCaseSource | null;
  created_at: string;
}

export interface EvalJudgeConfig {
  provider_id: string;
  provider_config_id?: string | null;
  model_name: string;
}

export type EvalRunStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

export interface EvalCriterionTally {
  name: string;
  kind: ScoreKind;
  passed: number;
  total: number;
}

/** Aggregates computed when a run ends; empty while it runs. */
export interface EvalRunSummary {
  cases?: number;
  attempts?: number;
  passed_cases?: number;
  pass_rate?: number;
  score?: number;
  first_try_rate?: number;
  errors?: number;
  avg_steps?: number;
  latency_p50_ms?: number;
  agent_cost_usd?: number | null;
  judge_cost_usd?: number | null;
  cost_usd?: number | null;
  criteria?: Record<string, EvalCriterionTally>;
}

export interface EvalRunBrief {
  id: string;
  dataset_id: string;
  agent_id: string;
  target_label: string;
  agent_version_id: string | null;
  status: EvalRunStatus;
  total: number;
  done: number;
  summary: EvalRunSummary;
  created_by_name: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface EvalDatasetSettings {
  name: string;
  description: string | null;
  criteria: EvalCriterion[];
  judge: EvalJudgeConfig | null;
  repetitions: number;
  allow_side_effect_tools: boolean;
}

export interface EvalDataset extends EvalDatasetSettings {
  id: string;
  agent_id: string;
  agent_name: string;
  revision: number;
  case_count: number;
  last_run: EvalRunBrief | null;
  can_edit: boolean;
  updated_at: string;
}

export interface EvalDatasetDetail extends EvalDataset {
  cases: EvalCase[];
  /** Average cost of one attempt in the latest completed run; null before any. */
  cost_per_attempt_usd: number | null;
}

export type ScoreKind = "output" | "trajectory" | "judge" | "case";

export interface EvalScore {
  criterion_id: string;
  name: string;
  kind: ScoreKind;
  passed: boolean;
  reason: string;
}

export interface EvalResultMetrics {
  steps?: number;
  nested_steps?: number;
  failed_tools?: number;
  blocked_tools?: number;
  delegations?: string[];
  tools?: string[];
  limit_reached?: boolean;
  latency_ms?: number;
  llm_calls?: number;
  input_tokens?: number;
  output_tokens?: number;
  agent_cost_usd?: number | null;
  judge_cost_usd?: number | null;
}

export interface EvalResult {
  id: string;
  case_id: string;
  attempt: number;
  status: "passed" | "failed" | "error";
  output: string;
  trajectory: ToolExecutionBadge[];
  metrics: EvalResultMetrics;
  scores: EvalScore[];
  score: number;
  first_try: boolean;
  error: string | null;
}

/** A case as frozen in a run. */
export interface EvalFrozenCase {
  id: string;
  position: number;
  input: string;
  expected_output: string | null;
  checks: EvalCaseChecks;
  tags: string[];
}

export interface EvalRunDetail extends EvalRunBrief {
  dataset_name: string;
  agent_name: string;
  repetitions: number;
  allow_side_effect_tools: boolean;
  cost_limit_usd: number | null;
  concurrency: number;
  judge: EvalJudgeConfig | null;
  error: string | null;
  cases: EvalFrozenCase[];
  criteria: EvalCriterion[];
  results: EvalResult[];
  baseline_run_id: string | null;
  can_edit: boolean;
}

export interface EvalRunCreate {
  /** `draft`, or a version UUID, number or `vN`. */
  target: string;
  repetitions?: number | null;
  cost_limit_usd?: number | null;
  /** Attempts run at the same time (1–5); lower it for providers with a request quota. */
  concurrency?: number;
}

export type EvalCaseChange =
  | "regression"
  | "fixed"
  | "unchanged_pass"
  | "unchanged_fail"
  | "new"
  | "removed";

export interface EvalCaseComparison {
  case_id: string;
  input: string;
  tags: string[];
  base_pass_rate: number | null;
  target_pass_rate: number | null;
  change: EvalCaseChange;
  base_output: string | null;
  target_output: string | null;
  base_steps: number | null;
  target_steps: number | null;
  /** Failed criteria with their frequency, e.g. "Under 30 s (2/3)". */
  base_failures: string[];
  target_failures: string[];
}

export interface EvalComparison {
  base: EvalRunBrief;
  target: EvalRunBrief;
  same_dataset: boolean;
  regressions: number;
  fixed: number;
  cases: EvalCaseComparison[];
}

export interface EvalAgentSummary {
  draft: EvalRunBrief | null;
  live: EvalRunBrief | null;
  regressions: number | null;
  history: EvalRunBrief[];
}

export const ACTIVE_RUN_STATUSES: EvalRunStatus[] = ["queued", "running"];
