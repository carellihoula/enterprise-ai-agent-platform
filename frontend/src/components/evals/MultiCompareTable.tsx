import React from "react";
import { cn } from "@/lib/utils";
import type { EvalRunBrief } from "@/types/eval";
import { CHANGE_LABELS, formatRate, formatTimestamp, rateTone } from "./evalFormat";
import type { GridRow } from "./multiCompare";

interface MultiCompareTableProps {
  /** Reference first, then the compared runs. */
  runs: EvalRunBrief[];
  rows: GridRow[];
}

const MOVE_TONES: Record<string, string> = {
  regression: "bg-rose-50 text-rose-700",
  fixed: "bg-emerald-50 text-emerald-700",
};

/**
 * Cases in rows, runs in columns: each cell shows the pass rate and the move against the reference.
 */
export const MultiCompareTable: React.FC<MultiCompareTableProps> = ({ runs, rows }) => (
  <div className="overflow-x-auto rounded-xl border border-zinc-200 bg-white">
    <table className="w-full text-xs">
      <thead className="border-b border-zinc-100 text-left text-zinc-500">
        <tr>
          <th className="px-3 py-2 font-medium">Question</th>
          {runs.map((run, index) => (
            <th key={run.id} className="px-3 py-2 text-center font-medium whitespace-nowrap">
              <div className="text-zinc-900">
                {run.target_label}
                {index === 0 && <span className="ml-1 font-normal text-zinc-400">(reference)</span>}
              </div>
              <div className="font-normal text-zinc-400">{formatTimestamp(run.created_at)}</div>
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="divide-y divide-zinc-100">
        {rows.map((row) => (
          <tr key={row.caseId}>
            <td className="max-w-sm px-3 py-2 text-zinc-800">
              <p className="line-clamp-2">{row.input}</p>
            </td>
            {row.cells.map((cell, index) => (
              <td
                key={runs[index]?.id ?? index}
                title={cell.failures.length ? `Failed: ${cell.failures.join(", ")}` : undefined}
                className="px-3 py-2 text-center"
              >
                <div className={cn("font-semibold tabular-nums", rateTone(cell.rate))}>
                  {cell.rate === null ? "–" : `${formatRate(cell.rate)} passed`}
                </div>
                {cell.change && MOVE_TONES[cell.change] && (
                  <span className={cn("mt-1 inline-block rounded-full px-2 py-0.5 text-xs font-medium", MOVE_TONES[cell.change])}>
                    {CHANGE_LABELS[cell.change]}
                  </span>
                )}
                {cell.failures.length > 0 && (
                  <div className="mt-1 line-clamp-2 text-xs text-zinc-400">{cell.failures[0]}</div>
                )}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);
