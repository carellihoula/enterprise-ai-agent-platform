/**
 * Data transfer types for the workspace observability API (usage, cost, latency, traces).
 */

export type ObservabilityRangeId = "24h" | "7d" | "30d" | "90d";

export type BreakdownDimension = "model" | "agent" | "kind" | "tool" | "user";

/** Who the usage figures cover: the whole workspace, one member, or one group. */
export type UsageScope =
  | { kind: "all" }
  | { kind: "user"; id: string }
  | { kind: "group"; id: string };

export interface ObservabilitySummary {
  start: string;
  end: string;
  calls: number;
  errors: number;
  error_rate: number;
  input_tokens: number;
  output_tokens: number;
  cached_input_tokens: number;
  cost_usd: number;
  unpriced_calls: number;
  estimated_calls: number;
  latency_p50_ms: number | null;
  latency_p95_ms: number | null;
  ttft_p50_ms: number | null;
  ttft_p95_ms: number | null;
}

export interface TimeseriesPoint {
  bucket_start: string;
  calls: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  errors: number;
}

export interface BreakdownRow {
  key: string;
  label: string;
  sublabel: string | null;
  calls: number;
  tokens: number;
  cost_usd: number;
  avg_latency_ms: number;
  errors: number;
}

export interface LlmCallItem {
  id: string;
  started_at: string;
  kind: string;
  provider_id: string;
  provider_name: string;
  model: string;
  agent_id: string | null;
  agent_name: string | null;
  user_id: string | null;
  user_name: string | null;
  session_id: string | null;
  trace_id: string | null;
  status: "ok" | "error" | "cancelled" | string;
  error_type: string | null;
  input_tokens: number;
  output_tokens: number;
  cached_input_tokens: number;
  reasoning_tokens: number;
  usage_estimated: boolean;
  cost_usd: number | null;
  latency_ms: number;
  ttft_ms: number | null;
}

export interface LlmCallPage {
  total: number;
  items: LlmCallItem[];
}

export interface TraceSpanItem {
  span_id: string;
  parent_span_id: string | null;
  kind: "turn" | "llm" | "tool" | string;
  name: string;
  status: string;
  started_at: string;
  duration_ms: number;
  attributes: Record<string, unknown>;
}

export interface ObservabilityWindow {
  start: string;
  end: string;
  bucket: "hour" | "day";
  /** Optional user or group narrowing; omitted means the whole workspace. */
  scope?: UsageScope;
}

/** Stable cache key for a window and its scope, used to key queries. */
export function observabilityWindowKey(timeWindow: ObservabilityWindow): string {
  const scope = timeWindow.scope ?? { kind: "all" };
  const scopeKey = scope.kind === "all" ? "all" : `${scope.kind}:${scope.id}`;
  return `${timeWindow.start}|${timeWindow.end}|${timeWindow.bucket}|${scopeKey}`;
}

export interface ModelPriceItem {
  id: string;
  provider_config_id: string | null;
  provider_id: string;
  /** Current display name: the custom name for custom providers. */
  provider_name: string;
  model: string;
  input_per_mtok: number;
  output_per_mtok: number;
  cache_read_per_mtok: number | null;
  cache_write_per_mtok: number | null;
  version: number;
  updated_at: string;
}

export interface UnpricedModel {
  provider_config_id: string | null;
  provider_id: string;
  provider_name: string;
  model: string;
  calls: number;
  /** False when the calls ran on a custom provider that has since been deleted. */
  can_price: boolean;
}

/** Provider configured in Models, offered by the price form. */
export interface ProviderOption {
  config_id: string;
  provider_id: string;
  name: string;
  models: string[];
}

export interface PricingOverview {
  providers: ProviderOption[];
  prices: ModelPriceItem[];
  unpriced_models: UnpricedModel[];
}

export interface ModelPriceUpsertPayload {
  /** Configured provider; takes precedence over provider_id. */
  provider_config_id: string | null;
  /** Only for providers used through environment keys (no configuration). */
  provider_id: string | null;
  model: string;
  input_per_mtok: number;
  output_per_mtok: number;
  cache_read_per_mtok: number | null;
  cache_write_per_mtok: number | null;
}

export interface ModelPriceUpsertResponse {
  price: ModelPriceItem;
  backfilled_calls: number;
}
