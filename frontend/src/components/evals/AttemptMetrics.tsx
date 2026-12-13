import React from "react";
import type { EvalResultMetrics } from "@/types/eval";
import { formatCost, formatDuration } from "./evalFormat";

/**
 * One line of figures describing how an attempt went.
 */
export const AttemptMetrics: React.FC<{ metrics: EvalResultMetrics }> = ({ metrics }) => {
  const items = [
    `${metrics.steps ?? 0} step${metrics.steps === 1 ? "" : "s"}`,
    metrics.nested_steps ? `${metrics.nested_steps} in sub-agents` : null,
    metrics.failed_tools ? `${metrics.failed_tools} failed` : null,
    metrics.blocked_tools ? `${metrics.blocked_tools} refused` : null,
    metrics.delegations?.length ? `delegated to ${metrics.delegations.join(", ")}` : null,
    metrics.limit_reached ? "stopped by a run limit" : null,
    formatDuration(metrics.latency_ms),
    `${metrics.llm_calls ?? 0} model call${metrics.llm_calls === 1 ? "" : "s"}`,
    formatCost(metrics.agent_cost_usd),
  ].filter(Boolean);
  return <p className="text-xs text-zinc-500">{items.join(" · ")}</p>;
};
