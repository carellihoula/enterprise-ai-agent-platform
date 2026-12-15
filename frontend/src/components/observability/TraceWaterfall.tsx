"use client";

import React, { useMemo } from "react";
import { Bot, Cpu, FlaskConical, Scale, Workflow, Wrench } from "lucide-react";
import { cn } from "@/lib/utils";
import { TraceSpanItem } from "@/types/observability";
import { formatCost, formatCount, formatDuration } from "./format";

interface TraceWaterfallProps {
  spans: TraceSpanItem[];
}

interface PositionedSpan {
  span: TraceSpanItem;
  depth: number;
  offsetPct: number;
  widthPct: number;
}

const KIND_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  turn: Bot,
  agent: Bot,
  llm: Cpu,
  tool: Wrench,
  workflow: Workflow,
  evaluation: FlaskConical,
  judge: Scale,
};

const KIND_BAR: Record<string, string> = {
  turn: "bg-zinc-300",
  agent: "bg-zinc-400",
  workflow: "bg-zinc-300",
  evaluation: "bg-zinc-300",
  judge: "bg-amber-500",
  llm: "bg-zinc-800",
  tool: "bg-sky-600",
};

/**
 * Orders spans depth-first under their parents and positions them on a shared timeline.
 */
function layoutSpans(spans: TraceSpanItem[]): { rows: PositionedSpan[]; totalMs: number } {
  if (spans.length === 0) return { rows: [], totalMs: 0 };
  const starts = spans.map((s) => Date.parse(s.started_at));
  const origin = Math.min(...starts);
  const end = Math.max(...spans.map((s, i) => starts[i] + s.duration_ms));
  const totalMs = Math.max(end - origin, 1);

  const ids = new Set(spans.map((s) => s.span_id));
  const children = new Map<string | null, TraceSpanItem[]>();
  for (const span of spans) {
    // [Orphans] Spans whose parent was pruned or not exported yet are shown at the root
    const parent = span.parent_span_id && ids.has(span.parent_span_id) ? span.parent_span_id : null;
    children.set(parent, [...(children.get(parent) ?? []), span]);
  }

  const rows: PositionedSpan[] = [];
  const visit = (parent: string | null, depth: number) => {
    const list = [...(children.get(parent) ?? [])].sort(
      (a, b) => Date.parse(a.started_at) - Date.parse(b.started_at),
    );
    for (const span of list) {
      const offset = Date.parse(span.started_at) - origin;
      rows.push({
        span,
        depth,
        offsetPct: (offset / totalMs) * 100,
        widthPct: Math.max((span.duration_ms / totalMs) * 100, 0.5),
      });
      visit(span.span_id, depth + 1);
    }
  };
  visit(null, 0);
  return { rows, totalMs };
}

function spanDetails(span: TraceSpanItem): string | null {
  if (span.kind !== "llm") return null;
  const attrs = span.attributes;
  const input = Number(attrs["gen_ai.usage.input_tokens"] ?? 0);
  const output = Number(attrs["gen_ai.usage.output_tokens"] ?? 0);
  const cost = attrs["platform.cost_usd"];
  const parts = [`${formatCount(input)} in / ${formatCount(output)} out`];
  if (typeof cost === "number") parts.push(formatCost(cost));
  const ttft = attrs["platform.ttft_ms"];
  if (typeof ttft === "number") parts.push(`TTFT ${formatDuration(ttft)}`);
  return parts.join(" · ");
}

/**
 * Gantt-style view of a turn: where the time went across LLM calls and tools.
 */
export const TraceWaterfall: React.FC<TraceWaterfallProps> = ({ spans }) => {
  const { rows, totalMs } = useMemo(() => layoutSpans(spans), [spans]);

  return (
    <div className="space-y-1">
      <div className="flex justify-between text-[11px] font-mono text-zinc-400 pl-[40%]">
        <span>0 ms</span>
        <span>{formatDuration(totalMs)}</span>
      </div>
      {rows.map(({ span, depth, offsetPct, widthPct }) => {
        const Icon = KIND_ICONS[span.kind] ?? Cpu;
        const details = spanDetails(span);
        const isError = span.status === "error";
        return (
          <div key={span.span_id} className="flex items-center gap-2 text-xs">
            <div
              className="w-[40%] min-w-0 flex items-center gap-1.5"
              style={{ paddingLeft: `${depth * 14}px` }}
            >
              <Icon className="w-3.5 h-3.5 shrink-0 text-zinc-400" />
              <div className="min-w-0">
                <div className={cn("truncate font-medium", isError ? "text-rose-600" : "text-zinc-800")}>
                  {span.name}
                </div>
                {details && <div className="truncate text-[12px] text-zinc-400">{details}</div>}
              </div>
            </div>
            <div className="relative flex-1 h-5 rounded bg-zinc-50">
              <div
                className={cn(
                  "absolute top-1 h-3 rounded-sm",
                  isError ? "bg-rose-500" : (KIND_BAR[span.kind] ?? "bg-zinc-500"),
                )}
                style={{ left: `${offsetPct}%`, width: `${widthPct}%` }}
                title={`${span.name}: ${formatDuration(span.duration_ms)}`}
              />
            </div>
            <div className="w-16 shrink-0 text-right font-mono text-zinc-500">
              {formatDuration(span.duration_ms)}
            </div>
          </div>
        );
      })}
    </div>
  );
};
