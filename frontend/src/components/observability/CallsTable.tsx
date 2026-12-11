"use client";

import React from "react";
import { ChevronLeft, ChevronRight, GitBranch } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LlmCallItem } from "@/types/observability";
import {
  formatCallKind,
  formatCost,
  formatCount,
  formatDuration,
  formatTimestamp,
} from "./format";

interface CallsTableProps {
  items: LlmCallItem[];
  total: number;
  page: number;
  pageSize: number;
  isLoading: boolean;
  onPageChange: (page: number) => void;
  onOpenTrace: (traceId: string) => void;
}

const STATUS_STYLES: Record<string, string> = {
  ok: "border-emerald-200 bg-emerald-50 text-emerald-700",
  error: "border-rose-200 bg-rose-50 text-rose-700",
  cancelled: "border-amber-200 bg-amber-50 text-amber-700",
};

/**
 * Paginated table of individual LLM calls; rows with a trace open the waterfall.
 */
export const CallsTable: React.FC<CallsTableProps> = ({
  items,
  total,
  page,
  pageSize,
  isLoading,
  onPageChange,
  onOpenTrace,
}) => {
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const firstRow = total === 0 ? 0 : page * pageSize + 1;
  const lastRow = Math.min(total, (page + 1) * pageSize);

  return (
    <div className="rounded-md border border-zinc-200 bg-white">
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-zinc-100 text-left text-zinc-500">
              <th className="px-4 py-2 font-medium">Time</th>
              <th className="px-4 py-2 font-medium">Model</th>
              <th className="px-4 py-2 font-medium">User</th>
              <th className="px-4 py-2 font-medium">Agent</th>
              <th className="px-4 py-2 font-medium">Type</th>
              <th className="px-4 py-2 font-medium">Status</th>
              <th className="px-4 py-2 font-medium text-right">Tokens in / out</th>
              <th className="px-4 py-2 font-medium text-right">Cost</th>
              <th className="px-4 py-2 font-medium text-right">Latency</th>
              <th className="px-4 py-2 font-medium text-right">TTFT</th>
              <th className="px-4 py-2" />
            </tr>
          </thead>
          <tbody className={isLoading ? "opacity-50" : undefined}>
            {items.length === 0 && (
              <tr>
                <td colSpan={11} className="px-4 py-10 text-center text-zinc-400">
                  {isLoading ? "Loading..." : "No LLM calls for this period."}
                </td>
              </tr>
            )}
            {items.map((call) => (
              <tr key={call.id} className="border-b border-zinc-50 last:border-0 hover:bg-zinc-50/60">
                <td className="px-4 py-2.5 whitespace-nowrap text-zinc-600">
                  {formatTimestamp(call.started_at)}
                </td>
                <td className="px-4 py-2.5 whitespace-nowrap">
                  <div className="font-medium text-zinc-900">{call.model}</div>
                  <div className="text-[12px] text-zinc-400">{call.provider_name}</div>
                </td>
                <td className="px-4 py-2.5 text-zinc-600 truncate max-w-40">
                  {call.user_name ?? "None"}
                </td>
                <td className="px-4 py-2.5 text-zinc-600 truncate max-w-40">{call.agent_name ?? "None"}</td>
                <td className="px-4 py-2.5 text-zinc-600">{formatCallKind(call.kind)}</td>
                <td className="px-4 py-2.5">
                  <Badge
                    variant="outline"
                    className={STATUS_STYLES[call.status] ?? ""}
                    title={call.error_type ?? undefined}
                  >
                    {call.status}
                  </Badge>
                </td>
                <td className="px-4 py-2.5 text-right font-mono whitespace-nowrap">
                  {formatCount(call.input_tokens)} / {formatCount(call.output_tokens)}
                  {call.usage_estimated && (
                    <span className="ml-1 text-zinc-400" title="Estimated: provider returned no usage">
                      ~
                    </span>
                  )}
                </td>
                <td className="px-4 py-2.5 text-right font-mono">{formatCost(call.cost_usd)}</td>
                <td className="px-4 py-2.5 text-right font-mono">{formatDuration(call.latency_ms)}</td>
                <td className="px-4 py-2.5 text-right font-mono">{formatDuration(call.ttft_ms)}</td>
                <td className="px-4 py-2.5 text-right">
                  {call.trace_id && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => onOpenTrace(call.trace_id as string)}
                      aria-label="Open trace"
                    >
                      <GitBranch className="w-3.5 h-3.5" />
                      Trace
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between border-t border-zinc-100 px-4 py-2.5 text-xs text-zinc-500">
        <span>
          {firstRow}-{lastRow} of {formatCount(total)}
        </span>
        <div className="flex items-center gap-1">
          <Button
            variant="outline"
            size="sm"
            disabled={page === 0 || isLoading}
            onClick={() => onPageChange(page - 1)}
            aria-label="Previous page"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
          </Button>
          <span className="px-2 font-mono">
            {page + 1} / {pageCount}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page + 1 >= pageCount || isLoading}
            onClick={() => onPageChange(page + 1)}
            aria-label="Next page"
          >
            <ChevronRight className="w-3.5 h-3.5" />
          </Button>
        </div>
      </div>
    </div>
  );
};
