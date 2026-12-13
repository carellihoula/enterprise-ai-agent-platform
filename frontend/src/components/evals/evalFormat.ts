/**
 * Display helpers shared by the evaluation views.
 */

import type { EvalCaseChange, EvalRunStatus } from "@/types/eval";

export { formatCost, formatDuration, formatTimestamp } from "@/components/observability/format";

/** Formats a ratio in [0, 1] as a whole percentage; a dash when unknown. */
export function formatRate(ratio: number | null | undefined): string {
  if (ratio === null || ratio === undefined) return "–";
  return `${Math.round(ratio * 100)}%`;
}

export const RUN_STATUS_LABELS: Record<EvalRunStatus, string> = {
  queued: "Queued",
  running: "Running",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Stopped",
};

export const CHANGE_LABELS: Record<EvalCaseChange, string> = {
  regression: "Regression",
  fixed: "Fixed",
  unchanged_pass: "Still passes",
  unchanged_fail: "Still fails",
  new: "New case",
  removed: "Removed case",
};

/** Tailwind classes coloring a pass rate. */
export function rateTone(ratio: number | null | undefined): string {
  if (ratio === null || ratio === undefined) return "text-zinc-400";
  if (ratio >= 0.9) return "text-emerald-700";
  if (ratio >= 0.6) return "text-amber-700";
  return "text-rose-700";
}
