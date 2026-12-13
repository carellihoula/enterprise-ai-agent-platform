import React from "react";
import { ChevronRight, FlaskConical, ListChecks, Trash2 } from "lucide-react";
import type { EvalDataset } from "@/types/eval";
import { RunStatusBadge } from "./RunStatusBadge";
import { formatRate, formatTimestamp, rateTone } from "./evalFormat";
import { cn } from "@/lib/utils";

interface DatasetListProps {
  datasets: EvalDataset[];
  onOpen: (datasetId: string) => void;
  /** Deletes a whole evaluation; shown on datasets the caller may edit. */
  onDelete?: (dataset: EvalDataset) => void;
}

/**
 * Lists datasets with their agent, size and latest result.
 */
export const DatasetList: React.FC<DatasetListProps> = ({ datasets, onOpen, onDelete }) => {
  if (datasets.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-zinc-300 bg-zinc-50/60 px-6 py-12 text-center">
        <FlaskConical className="mx-auto w-6 h-6 text-zinc-400" />
        <p className="mt-3 text-sm font-medium text-zinc-800">No dataset yet</p>
        <p className="mt-1 text-xs text-zinc-500">
          Create one, add the questions your agent must handle, then run it on the draft before
          publishing.
        </p>
      </div>
    );
  }
  return (
    <ul className="divide-y divide-zinc-100 rounded-xl border border-zinc-200 bg-white">
      {datasets.map((dataset) => {
        const run = dataset.last_run;
        const rate = run?.status === "completed" ? run.summary.pass_rate : undefined;
        return (
          <li key={dataset.id} className="flex items-center">
            <button
              type="button"
              onClick={() => onOpen(dataset.id)}
              className="flex min-w-0 flex-1 items-center gap-4 px-4 py-3 text-left hover:bg-zinc-50 cursor-pointer"
            >
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-zinc-100">
                <ListChecks className="w-4 h-4 text-zinc-600" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-medium text-zinc-900">{dataset.name}</div>
                <div className="truncate text-xs text-zinc-500">
                  {dataset.agent_name} · {dataset.case_count} case{dataset.case_count === 1 ? "" : "s"} ·
                  {" "}updated {formatTimestamp(dataset.updated_at)}
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-3">
                {run && run.status !== "completed" && <RunStatusBadge run={run} />}
                {run && rate !== undefined && (
                  <div className="text-right">
                    <div className={cn("text-sm font-semibold tabular-nums", rateTone(rate))}>
                      {formatRate(rate)}
                    </div>
                    <div className="text-xs text-zinc-400">{run.target_label}</div>
                  </div>
                )}
                <ChevronRight className="w-4 h-4 text-zinc-300" />
              </div>
            </button>
            {onDelete && dataset.can_edit && (
              <button
                type="button"
                aria-label={`Delete ${dataset.name}`}
                onClick={() => onDelete(dataset)}
                className="mx-2 rounded-md p-2 text-zinc-400 hover:bg-rose-50 hover:text-rose-600 cursor-pointer"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
};
