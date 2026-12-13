import React from "react";
import { cn } from "@/lib/utils";
import type { EvalCaseComparison } from "@/types/eval";
import { CHANGE_LABELS, formatRate } from "./evalFormat";

const CHANGE_TONES: Record<EvalCaseComparison["change"], string> = {
  regression: "bg-rose-50 text-rose-700",
  fixed: "bg-emerald-50 text-emerald-700",
  unchanged_pass: "bg-zinc-100 text-zinc-600",
  unchanged_fail: "bg-amber-50 text-amber-700",
  new: "bg-sky-50 text-sky-700",
  removed: "bg-zinc-100 text-zinc-500",
};

interface SideProps {
  output: string | null;
  rate: number | null;
  steps: number | null;
  failures: string[];
}

/** One side of a compared case: how often it passed, why it failed, and its answer. */
const Side: React.FC<SideProps> = ({ output, rate, steps, failures }) => (
  <div className="min-w-0 space-y-1.5">
    <div className="text-xs text-zinc-500">
      {rate === null ? "Not run" : `${formatRate(rate)} passed`}
      {steps !== null ? ` · ${steps.toFixed(1)} steps` : ""}
    </div>
    {failures.length > 0 && (
      <ul className="flex flex-wrap gap-1">
        {failures.map((failure) => (
          <li key={failure} className="rounded bg-rose-50 px-1.5 py-0.5 text-xs text-rose-700">
            {failure}
          </li>
        ))}
      </ul>
    )}
    <p className="line-clamp-6 whitespace-pre-wrap text-xs text-zinc-800">{output || "–"}</p>
  </div>
);

/**
 * A case compared between two runs: the change, then both answers side by side.
 */
export const ComparisonRow: React.FC<{ entry: EvalCaseComparison }> = ({ entry }) => (
  <li className="space-y-2 px-4 py-3">
    <div className="flex items-start gap-2">
      <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-xs font-medium", CHANGE_TONES[entry.change])}>
        {CHANGE_LABELS[entry.change]}
      </span>
      <p className="line-clamp-2 text-xs font-medium text-zinc-900">{entry.input}</p>
    </div>
    <div className="grid gap-3 md:grid-cols-2">
      <div className="rounded-lg border border-zinc-200 bg-zinc-50/60 px-3 py-2">
        <Side
          output={entry.base_output}
          rate={entry.base_pass_rate}
          steps={entry.base_steps}
          failures={entry.base_failures ?? []}
        />
      </div>
      <div className="rounded-lg border border-zinc-200 px-3 py-2">
        <Side
          output={entry.target_output}
          rate={entry.target_pass_rate}
          steps={entry.target_steps}
          failures={entry.target_failures ?? []}
        />
      </div>
    </div>
  </li>
);
