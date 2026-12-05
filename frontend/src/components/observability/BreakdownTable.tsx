"use client";

import React from "react";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BreakdownDimension, BreakdownRow } from "@/types/observability";
import { formatCallKind, formatCost, formatCount, formatDuration } from "./format";

const DIMENSION_OPTIONS: { id: BreakdownDimension; label: string }[] = [
  { id: "model", label: "Models" },
  { id: "agent", label: "Agents" },
  { id: "user", label: "Users" },
  { id: "kind", label: "Call type" },
  { id: "tool", label: "Tools" },
];

interface BreakdownTableProps {
  rows: BreakdownRow[];
  dimension: BreakdownDimension;
  onDimensionChange: (dimension: BreakdownDimension) => void;
  isLoading: boolean;
  /** Hides the Users tab when the page is already scoped to one user. */
  hideUserDimension?: boolean;
  /** Drill-down from a Users row into that user's scope. */
  onSelectUser?: (userId: string) => void;
}

/**
 * Usage grouped by model, agent, call type, or tool, with a relative share bar.
 */
export const BreakdownTable: React.FC<BreakdownTableProps> = ({
  rows,
  dimension,
  onDimensionChange,
  isLoading,
  hideUserDimension = false,
  onSelectUser,
}) => {
  const dimensionOptions = hideUserDimension
    ? DIMENSION_OPTIONS.filter((o) => o.id !== "user")
    : DIMENSION_OPTIONS;
  // [Drill-down] "none" marks calls without a user (system jobs, deleted accounts)
  const canDrillDown = (row: BreakdownRow) =>
    dimension === "user" && onSelectUser !== undefined && row.key !== "none";
  const isTool = dimension === "tool";
  // [Bottlenecks] Tools are ranked by latency, everything else by cost
  const shareMax = rows.reduce(
    (acc, r) => Math.max(acc, isTool ? r.avg_latency_ms : r.cost_usd),
    0,
  );

  return (
    <div className="rounded-md border border-zinc-200 bg-white">
      <div className="flex items-center justify-between gap-3 p-4 pb-3">
        <h2 className="text-sm font-semibold text-zinc-900">Breakdown</h2>
        <TabsList aria-label="Breakdown dimension">
          {dimensionOptions.map((option) => (
            <TabsTrigger
              key={option.id}
              active={dimension === option.id}
              onClick={() => onDimensionChange(option.id)}
            >
              {option.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-y border-zinc-100 text-left text-zinc-500">
              <th className="px-4 py-2 font-medium">Name</th>
              <th className="px-4 py-2 font-medium text-right">Calls</th>
              {!isTool && <th className="px-4 py-2 font-medium text-right">Tokens</th>}
              {!isTool && <th className="px-4 py-2 font-medium text-right">Cost</th>}
              <th className="px-4 py-2 font-medium text-right">Avg latency</th>
              <th className="px-4 py-2 font-medium text-right">Errors</th>
            </tr>
          </thead>
          <tbody className={isLoading ? "opacity-50" : undefined}>
            {rows.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-zinc-400">
                  {isLoading ? "Loading..." : "No data for this period."}
                </td>
              </tr>
            )}
            {rows.map((row) => {
              const shareValue = isTool ? row.avg_latency_ms : row.cost_usd;
              const sharePct = shareMax > 0 ? (shareValue / shareMax) * 100 : 0;
              const label = dimension === "kind" ? formatCallKind(row.label) : row.label;
              return (
                <tr
                  key={row.key}
                  className={
                    canDrillDown(row)
                      ? "border-b border-zinc-50 last:border-0 cursor-pointer hover:bg-zinc-50/60"
                      : "border-b border-zinc-50 last:border-0"
                  }
                  title={canDrillDown(row) ? "Show this user's usage" : undefined}
                  onClick={canDrillDown(row) ? () => onSelectUser?.(row.key) : undefined}
                >
                  <td className="px-4 py-2.5">
                    <div className="font-medium text-zinc-900 truncate max-w-xs">{label}</div>
                    {row.sublabel && (
                      <div className="text-[11px] text-zinc-400">{row.sublabel}</div>
                    )}
                    <div className="mt-1 h-1 w-full max-w-xs rounded-full bg-zinc-100">
                      <div
                        className="h-1 rounded-full bg-zinc-700"
                        style={{ width: `${sharePct}%` }}
                      />
                    </div>
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono">{formatCount(row.calls)}</td>
                  {!isTool && (
                    <td className="px-4 py-2.5 text-right font-mono">{formatCount(row.tokens)}</td>
                  )}
                  {!isTool && (
                    <td className="px-4 py-2.5 text-right font-mono">{formatCost(row.cost_usd)}</td>
                  )}
                  <td className="px-4 py-2.5 text-right font-mono">
                    {formatDuration(row.avg_latency_ms)}
                  </td>
                  <td
                    className={
                      row.errors > 0
                        ? "px-4 py-2.5 text-right font-mono text-rose-600"
                        : "px-4 py-2.5 text-right font-mono text-zinc-400"
                    }
                  >
                    {row.errors}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
