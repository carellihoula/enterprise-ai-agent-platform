"use client";

import React, { useMemo } from "react";
import { BarChart3 } from "lucide-react";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { TimeseriesPoint } from "@/types/observability";
import { formatBucketLabel, formatCost, formatCount } from "./format";

export type ChartMetric = "cost" | "tokens" | "calls";

const METRIC_OPTIONS: { id: ChartMetric; label: string }[] = [
  { id: "cost", label: "Cost" },
  { id: "tokens", label: "Tokens" },
  { id: "calls", label: "Calls" },
];

interface UsageBarChartProps {
  points: TimeseriesPoint[];
  bucket: "hour" | "day";
  metric: ChartMetric;
  onMetricChange: (metric: ChartMetric) => void;
}

function metricValue(point: TimeseriesPoint, metric: ChartMetric): number {
  if (metric === "cost") return point.cost_usd;
  if (metric === "tokens") return point.input_tokens + point.output_tokens;
  return point.calls;
}

function formatMetric(value: number, metric: ChartMetric): string {
  return metric === "cost" ? formatCost(value) : formatCount(value);
}

/**
 * Lightweight bar chart of usage per time bucket, drawn with Tailwind only.
 */
export const UsageBarChart: React.FC<UsageBarChartProps> = ({
  points,
  bucket,
  metric,
  onMetricChange,
}) => {
  const max = useMemo(
    () => points.reduce((acc, p) => Math.max(acc, metricValue(p, metric)), 0),
    [points, metric],
  );
  // [Empty State] The API returns every bucket of the range, including zero-valued ones
  const hasData = points.some((p) => p.calls > 0);
  // [Readability] Thin out x-axis labels so they never overlap on long ranges
  const labelEvery = Math.max(1, Math.ceil(points.length / 8));

  return (
    <div className="rounded-md border border-zinc-200 bg-white p-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-sm font-semibold text-zinc-900">Usage over time</h2>
        <TabsList aria-label="Chart metric">
          {METRIC_OPTIONS.map((option) => (
            <TabsTrigger
              key={option.id}
              active={metric === option.id}
              onClick={() => onMetricChange(option.id)}
            >
              {option.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </div>

      {!hasData ? (
        <div className="h-44 flex flex-col items-center justify-center gap-2 text-xs text-zinc-400">
          <BarChart3 className="w-5 h-5" />
          No LLM calls in this period.
        </div>
      ) : (
        <div className="mt-4">
          <div className="h-44 flex items-end gap-1" role="img" aria-label="Usage per period">
            {points.map((point) => {
              const value = metricValue(point, metric);
              const heightPct = max > 0 ? Math.max((value / max) * 100, value > 0 ? 2 : 0) : 0;
              const label = formatBucketLabel(point.bucket_start, bucket);
              return (
                <div
                  key={point.bucket_start}
                  className="flex-1 min-w-0 h-full flex items-end justify-center group"
                >
                  {/* [Readability] Cap bar width so sparse ranges never render as a solid block */}
                  <div
                    className="w-full max-w-8 rounded-t-sm bg-zinc-800 group-hover:bg-zinc-600 transition-colors"
                    style={{ height: `${heightPct}%` }}
                    title={`${label}: ${formatMetric(value, metric)} (${point.calls} calls)`}
                  />
                </div>
              );
            })}
          </div>
          <div className="mt-1.5 flex gap-1">
            {points.map((point, idx) => (
              <div
                key={point.bucket_start}
                className="flex-1 text-center text-[10px] font-mono text-zinc-400 truncate"
              >
                {idx % labelEvery === 0 ? formatBucketLabel(point.bucket_start, bucket) : ""}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
