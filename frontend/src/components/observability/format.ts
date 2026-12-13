/**
 * Display formatters shared by observability components.
 */

const compactNumber = new Intl.NumberFormat("en-US", {
  notation: "compact",
  maximumFractionDigits: 1,
});

/** Formats a token or call count compactly (e.g. 12.4K). */
export function formatCount(value: number): string {
  return compactNumber.format(value);
}

/** Formats a USD cost, keeping precision for sub-cent amounts. */
export function formatCost(value: number | null | undefined): string {
  if (value === null || value === undefined) return "n/a";
  if (value === 0) return "$0.00";
  if (value < 0.01) return `$${value.toFixed(4)}`;
  return `$${value.toFixed(2)}`;
}

/** Formats a millisecond duration as ms or seconds. */
export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "n/a";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(ms < 10_000 ? 2 : 1)} s`;
}

/** Formats a ratio in [0, 1] as a percentage. */
export function formatPercent(ratio: number): string {
  return `${(ratio * 100).toFixed(ratio > 0 && ratio < 0.01 ? 2 : 1)}%`;
}

/** Formats an ISO timestamp as a short local date and time. */
export function formatTimestamp(iso: string): string {
  return new Date(iso).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Formats a timeseries bucket label for hourly or daily granularity. */
export function formatBucketLabel(bucketStart: string, bucket: "hour" | "day"): string {
  // [Timezone] Buckets are UTC; SQLite returns them without an offset marker
  const normalized = /[zZ]|[+-]\d\d:?\d\d$/.test(bucketStart)
    ? bucketStart
    : `${bucketStart.replace(" ", "T")}Z`;
  const date = new Date(normalized);
  return bucket === "hour"
    ? date.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

/** Human-readable label for an LLM call kind. */
export function formatCallKind(kind: string): string {
  if (kind === "chat") return "Chat";
  if (kind === "memory_maintenance") return "Memory";
  if (kind === "subagent") return "Sub-agent";
  if (kind === "eval") return "Evaluation";
  if (kind === "eval_judge") return "Evaluation judge";
  if (kind === "connection_test") return "Connection test";
  return kind.replace(/_/g, " ");
}
