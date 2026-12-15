/**
 * Central React Query keys.
 *
 * Every workspace-scoped key starts with ["ws", workspaceId] so that data from two
 * workspaces can never be confused, and a whole workspace can be invalidated at once.
 */

import type { BreakdownDimension, ObservabilityWindow } from "@/types/observability";

const ws = (workspaceId: string | null) => ["ws", workspaceId ?? "none"] as const;

export const queryKeys = {
  // [Global] The catalog ships with the platform and is the same for every workspace
  modelCatalog: (providerId: string, mode: string) => ["model-catalog", providerId, mode] as const,
  catalogModel: (providerId: string, model: string) =>
    ["model-catalog", providerId, "model", model] as const,
  workspace: (workspaceId: string | null) => ws(workspaceId),
  members: (workspaceId: string | null) => [...ws(workspaceId), "members"] as const,
  groups: (workspaceId: string | null) => [...ws(workspaceId), "groups"] as const,
  auditLogs: (workspaceId: string | null, family: string, actorId: string, period: string) =>
    [...ws(workspaceId), "audit-logs", family, actorId, period] as const,
  auditActors: (workspaceId: string | null) => [...ws(workspaceId), "audit-logs", "actors"] as const,
  providerConfigs: (workspaceId: string | null) => [...ws(workspaceId), "provider-configs"] as const,
  builtinTools: (workspaceId: string | null) => [...ws(workspaceId), "builtin-tools"] as const,
  mcpCatalog: (workspaceId: string | null) => [...ws(workspaceId), "mcp-catalog"] as const,
  mcpConfig: (workspaceId: string | null, agentId: string | null) =>
    [...ws(workspaceId), "mcp-config", agentId ?? "global"] as const,
  observability: (workspaceId: string | null) => [...ws(workspaceId), "observability"] as const,
  usageSummary: (workspaceId: string | null, w: ObservabilityWindow) =>
    [...ws(workspaceId), "observability", "summary", w] as const,
  usageTimeseries: (workspaceId: string | null, w: ObservabilityWindow) =>
    [...ws(workspaceId), "observability", "timeseries", w] as const,
  usageBreakdown: (workspaceId: string | null, w: ObservabilityWindow, d: BreakdownDimension) =>
    [...ws(workspaceId), "observability", "breakdown", w, d] as const,
  llmCalls: (workspaceId: string | null, w: ObservabilityWindow, status: string, page: number) =>
    [...ws(workspaceId), "observability", "calls", w, status, page] as const,
  trace: (workspaceId: string | null, traceId: string) =>
    [...ws(workspaceId), "observability", "trace", traceId] as const,
  pricing: (workspaceId: string | null) => [...ws(workspaceId), "observability", "pricing"] as const,
  sessions: (workspaceId: string | null) => [...ws(workspaceId), "sessions"] as const,
  sessionDetail: (workspaceId: string | null, sessionId: string) =>
    [...ws(workspaceId), "sessions", "detail", sessionId] as const,
  sessionContext: (workspaceId: string | null, sessionId: string) =>
    [...ws(workspaceId), "sessions", "context", sessionId] as const,
  knowledgeBases: (workspaceId: string | null, agentId: string) =>
    [...ws(workspaceId), "knowledge", "bases", agentId] as const,
  knowledge: (workspaceId: string | null) => [...ws(workspaceId), "knowledge"] as const,
  skills: (workspaceId: string | null) => [...ws(workspaceId), "skills"] as const,
  subagents: (workspaceId: string | null) => [...ws(workspaceId), "subagents"] as const,
  agentVersions: (workspaceId: string | null, agentId: string) =>
    [...ws(workspaceId), "agent-versions", agentId] as const,
  agentVersion: (workspaceId: string | null, agentId: string, ref: string) =>
    [...ws(workspaceId), "agent-versions", agentId, ref] as const,
  visionCheck: (workspaceId: string | null, agentId: string, choice: string) =>
    [...ws(workspaceId), "knowledge", "visionCheck", agentId, choice] as const,
  knowledgeDocuments: (workspaceId: string | null, kbId: string) =>
    [...ws(workspaceId), "knowledge", "documents", kbId] as const,
  evals: (workspaceId: string | null) => [...ws(workspaceId), "evals"] as const,
  workflows: (workspaceId: string | null) => [...ws(workspaceId), "workflows"] as const,
  workflow: (workspaceId: string | null, workflowId: string) =>
    [...ws(workspaceId), "workflows", workflowId] as const,
  workflowRuns: (workspaceId: string | null, workflowId: string) =>
    [...ws(workspaceId), "workflows", workflowId, "runs"] as const,
  workflowRun: (workspaceId: string | null, workflowId: string, runId: string) =>
    [...ws(workspaceId), "workflows", workflowId, "runs", runId] as const,
  evalDatasets: (workspaceId: string | null, agentId: string | null) =>
    [...ws(workspaceId), "evals", "datasets", agentId ?? "all"] as const,
  evalDataset: (workspaceId: string | null, datasetId: string) =>
    [...ws(workspaceId), "evals", "dataset", datasetId] as const,
  evalRuns: (workspaceId: string | null, datasetId: string | null) =>
    [...ws(workspaceId), "evals", "runs", datasetId ?? "all"] as const,
  evalRun: (workspaceId: string | null, runId: string) =>
    [...ws(workspaceId), "evals", "run", runId] as const,
  evalComparison: (workspaceId: string | null, baseId: string, targetId: string) =>
    [...ws(workspaceId), "evals", "compare", baseId, targetId] as const,
  evalAgentSummary: (workspaceId: string | null, agentId: string) =>
    [...ws(workspaceId), "evals", "agent-summary", agentId] as const,
  currentUser: () => ["me"] as const,
  // [Instance Scope] Instance settings are shared by every workspace, so they live outside ["ws", ...]
  instanceStatus: () => ["instance", "status"] as const,
  instanceSso: () => ["instance", "sso"] as const,
  instanceSmtp: () => ["instance", "smtp"] as const,
  instanceExport: () => ["instance", "observability-export"] as const,
  instanceUsers: () => ["instance", "users"] as const,
  instanceScim: () => ["instance", "scim"] as const,
};
