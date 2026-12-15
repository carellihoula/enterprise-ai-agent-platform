/**
 * Display helpers for workflow runs.
 */

import type { WorkflowRunStatus } from "@/types/workflow";

export const RUN_STATUS_LABEL: Record<WorkflowRunStatus, string> = {
  queued: "Starting",
  running: "Running",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Stopped",
};

/**
 * Formats a run time as a short local date and time.
 */
export function formatRunTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/**
 * Formats a step duration in seconds.
 */
export function formatLatency(ms: number | undefined): string | null {
  if (ms === undefined) return null;
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}
