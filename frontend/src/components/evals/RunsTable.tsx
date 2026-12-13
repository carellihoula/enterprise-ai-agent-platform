import React from "react";
import { ChevronRight, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { EvalRunBrief } from "@/types/eval";
import { RunStatusBadge } from "./RunStatusBadge";
import { formatCost, formatRate, formatTimestamp, rateTone } from "./evalFormat";

interface RunsTableProps {
  runs: EvalRunBrief[];
  /** Runs ticked for comparison. */
  selected?: string[];
  onToggleSelect?: (runId: string) => void;
  /** Ticks or unticks every finished run at once. */
  onToggleAll?: (checked: boolean) => void;
  onOpen: (runId: string) => void;
  emptyText?: string;
  /** Names by dataset id; adds a Dataset column when runs of several datasets are mixed. */
  datasetNames?: Record<string, string>;
  /** Shows a delete button on finished runs. */
  onDelete?: (run: EvalRunBrief) => void;
}

/**
 * Lists runs with their target, pass rate, first-try rate and cost.
 */
export const RunsTable: React.FC<RunsTableProps> = ({ runs, selected, onToggleSelect, onToggleAll, onOpen, emptyText, datasetNames, onDelete }) => {
  const selectable = runs.filter((run) => run.status !== "queued" && run.status !== "running");
  const ticked = selectable.filter((run) => selected?.includes(run.id)).length;
  if (runs.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-zinc-300 px-4 py-8 text-center text-xs text-zinc-500">
        {emptyText ?? "No run yet."}
      </p>
    );
  }
  return (
    <div className="overflow-x-auto rounded-xl border border-zinc-200 bg-white">
      <table className="w-full text-xs">
        <thead className="border-b border-zinc-100 text-left text-zinc-500">
          <tr>
            {onToggleSelect && (
              <th className="w-8 px-3 py-2">
                {onToggleAll && (
                  <input
                    type="checkbox"
                    aria-label="Select all runs"
                    disabled={selectable.length === 0}
                    checked={selectable.length > 0 && ticked === selectable.length}
                    ref={(box) => {
                      if (box) box.indeterminate = ticked > 0 && ticked < selectable.length;
                    }}
                    onChange={(e) => onToggleAll(e.target.checked)}
                    className="h-3.5 w-3.5 accent-zinc-900 cursor-pointer"
                  />
                )}
              </th>
            )}
            {datasetNames && <th className="px-3 py-2 font-medium">Dataset</th>}
            <th className="px-3 py-2 font-medium">Target</th>
            <th className="px-3 py-2 font-medium">Status</th>
            <th className="px-3 py-2 text-right font-medium">Pass rate</th>
            <th className="px-3 py-2 text-right font-medium">First try</th>
            <th className="px-3 py-2 text-right font-medium">Cost</th>
            <th className="px-3 py-2 font-medium">Started</th>
            <th className="w-6" />
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100">
          {runs.map((run) => {
            const finished = run.status === "completed";
            return (
              <tr key={run.id} onClick={() => onOpen(run.id)} className="cursor-pointer hover:bg-zinc-50">
                {onToggleSelect && (
                  <td className="px-3 py-2" onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      aria-label="Select run"
                      disabled={run.status === "queued" || run.status === "running"}
                      checked={selected?.includes(run.id) ?? false}
                      onChange={() => onToggleSelect(run.id)}
                      className="h-3.5 w-3.5 accent-zinc-900 cursor-pointer"
                    />
                  </td>
                )}
                {datasetNames && (
                  <td className="max-w-48 truncate px-3 py-2 text-zinc-700">
                    {datasetNames[run.dataset_id] ?? "Deleted dataset"}
                  </td>
                )}
                <td className="px-3 py-2 font-medium text-zinc-900">{run.target_label}</td>
                <td className="px-3 py-2"><RunStatusBadge run={run} /></td>
                <td className={cn("px-3 py-2 text-right font-semibold tabular-nums", finished && rateTone(run.summary.pass_rate))}>
                  {finished ? formatRate(run.summary.pass_rate) : "–"}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-zinc-600">
                  {finished ? formatRate(run.summary.first_try_rate) : "–"}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-zinc-600">
                  {finished ? formatCost(run.summary.cost_usd) : "–"}
                </td>
                <td className="px-3 py-2 whitespace-nowrap text-zinc-500">
                  {formatTimestamp(run.created_at)}
                  {run.created_by_name ? ` · ${run.created_by_name}` : ""}
                </td>
                <td className="pr-3" onClick={(e) => onDelete && e.stopPropagation()}>
                  {onDelete ? (
                    <button
                      type="button"
                      aria-label="Delete run"
                      disabled={run.status === "queued" || run.status === "running"}
                      onClick={() => onDelete(run)}
                      className="rounded p-1 text-zinc-400 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-30 disabled:hover:bg-transparent cursor-pointer disabled:cursor-not-allowed"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  ) : (
                    <ChevronRight className="w-3.5 h-3.5 text-zinc-300" />
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
