import React from "react";
import type { EvalRunBrief } from "@/types/eval";
import { cn } from "@/lib/utils";
import { formatRate, rateTone } from "./evalFormat";

interface VersionTrendProps {
  /** Dataset the runs belong to: pass rates are only comparable within one dataset. */
  datasetName: string;
  /** Finished runs of that dataset, newest first. */
  runs: EvalRunBrief[];
  onOpen: (runId: string) => void;
}

/** Latest run of each version, oldest first. */
function latestPerVersion(runs: EvalRunBrief[]): EvalRunBrief[] {
  const latest = new Map<string, EvalRunBrief>();
  for (const run of runs) if (!latest.has(run.target_label)) latest.set(run.target_label, run);
  return [...latest.values()].reverse();
}

/**
 * Pass rate of each version on one dataset, as a strip of bars.
 */
export const VersionTrend: React.FC<VersionTrendProps> = ({ datasetName, runs, onOpen }) => (
  <div className="rounded-xl border border-zinc-200 px-4 py-3">
    <p className="mb-2 truncate text-xs font-medium text-zinc-600">{datasetName}</p>
    <div className="flex items-end gap-3">
      {latestPerVersion(runs).map((run) => {
        const rate = run.summary.pass_rate ?? 0;
        return (
          <button
            key={run.id}
            type="button"
            onClick={() => onOpen(run.id)}
            className="flex w-12 flex-col items-center gap-1 cursor-pointer"
          >
            <span className={cn("text-xs font-semibold tabular-nums", rateTone(rate))}>{formatRate(rate)}</span>
            <div className="flex h-16 w-6 items-end rounded bg-zinc-100">
              <div className="w-full rounded bg-zinc-800" style={{ height: `${Math.max(rate * 100, 4)}%` }} />
            </div>
            <span className="text-xs text-zinc-500">{run.target_label}</span>
          </button>
        );
      })}
    </div>
  </div>
);
