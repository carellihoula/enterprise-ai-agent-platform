/**
 * Types of workflows: agent chains drawn on a canvas, and their runs.
 */

export type WorkflowNodeType = "start" | "agent" | "end";

/** Settings of a node; only agent nodes use them. */
export interface WorkflowNodeData {
  agent_id?: string | null;
  prompt?: string;
}

export interface WorkflowGraphNode {
  id: string;
  type: WorkflowNodeType;
  position: { x: number; y: number };
  data: WorkflowNodeData;
}

export interface WorkflowGraphEdge {
  id: string;
  source: string;
  target: string;
}

export interface WorkflowGraph {
  nodes: WorkflowGraphNode[];
  edges: WorkflowGraphEdge[];
}

export type WorkflowRunStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

export type WorkflowStepStatus = "pending" | "running" | "completed" | "failed" | "skipped";

export const ACTIVE_WORKFLOW_RUN_STATUSES: WorkflowRunStatus[] = ["queued", "running"];

export interface WorkflowRunBrief {
  id: string;
  status: WorkflowRunStatus;
  input: string;
  error?: string | null;
  created_at: string;
  finished_at?: string | null;
}

export interface WorkflowRunStep {
  node_id: string;
  agent_id: string;
  agent_name: string;
  prompt: string;
  number?: number;
  /** Node ids whose answers the step waits for; `input` is the run input. */
  after?: string[];
  wave?: number;
  status: WorkflowStepStatus;
  input?: string;
  output?: string;
  error?: string | null;
  latency_ms?: number;
  limit_reached?: boolean;
}

export interface WorkflowRunDetail extends WorkflowRunBrief {
  workflow_id: string;
  steps: WorkflowRunStep[];
  output?: string | null;
}

export interface WorkflowSummary {
  id: string;
  name: string;
  description?: string | null;
  step_count: number;
  runnable: boolean;
  last_run?: WorkflowRunBrief | null;
  updated_at: string;
}

export interface WorkflowDetail extends WorkflowSummary {
  graph: WorkflowGraph;
  issues: string[];
}

export interface WorkflowUpdate {
  name?: string;
  description?: string | null;
  graph?: WorkflowGraph;
}

/** Agent that a step can use. */
export interface WorkflowAgentOption {
  id: string;
  name: string;
  avatar?: string | null;
  published: boolean;
}
