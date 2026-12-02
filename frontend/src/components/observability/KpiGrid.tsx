"use client";

import React from "react";
import { AlertTriangle, Coins, Gauge, Hash, Timer, Zap } from "lucide-react";
import { ObservabilitySummary } from "@/types/observability";
import { formatCost, formatCount, formatDuration, formatPercent } from "./format";

interface KpiCardProps {
  label: string;
  value: string;
  hint?: string;
  icon: React.ComponentType<{ className?: string }>;
}

/**
 * Single headline metric tile.
 */
const KpiCard: React.FC<KpiCardProps> = ({ label, value, hint, icon: Icon }) => (
  <div className="p-3.5 rounded-md border border-zinc-200 bg-white">
    <div className="flex items-center justify-between">
      <span className="text-xs text-zinc-500">{label}</span>
      <Icon className="w-3.5 h-3.5 text-zinc-400" />
    </div>
    <div className="mt-2 flex items-baseline gap-2 min-w-0">
      <span className="text-xl font-bold text-zinc-900">{value}</span>
      {hint && <span className="text-[11px] font-mono text-zinc-400 truncate">{hint}</span>}
    </div>
  </div>
);

interface KpiGridProps {
  summary: ObservabilitySummary | null;
}

/**
 * Grid of headline cost, volume, latency, and reliability metrics.
 */
export const KpiGrid: React.FC<KpiGridProps> = ({ summary }) => {
  const s = summary;
  const unpricedHint =
    s && s.unpriced_calls > 0 ? `${formatCount(s.unpriced_calls)} unpriced calls` : "USD";
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
      <KpiCard label="Cost" value={formatCost(s?.cost_usd ?? 0)} hint={unpricedHint} icon={Coins} />
      <KpiCard label="LLM calls" value={formatCount(s?.calls ?? 0)} icon={Hash} />
      <KpiCard
        label="Tokens"
        value={formatCount((s?.input_tokens ?? 0) + (s?.output_tokens ?? 0))}
        hint={s ? `${formatCount(s.cached_input_tokens)} cached` : undefined}
        icon={Zap}
      />
      <KpiCard
        label="Latency p50"
        value={formatDuration(s?.latency_p50_ms)}
        hint={s?.latency_p95_ms != null ? `p95 ${formatDuration(s.latency_p95_ms)}` : undefined}
        icon={Timer}
      />
      <KpiCard
        label="Time to first token"
        value={formatDuration(s?.ttft_p50_ms)}
        hint={s?.ttft_p95_ms != null ? `p95 ${formatDuration(s.ttft_p95_ms)}` : undefined}
        icon={Gauge}
      />
      <KpiCard
        label="Error rate"
        value={formatPercent(s?.error_rate ?? 0)}
        hint={s ? `${formatCount(s.errors)} errors` : undefined}
        icon={AlertTriangle}
      />
    </div>
  );
};
