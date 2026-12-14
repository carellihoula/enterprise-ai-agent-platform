import React, { useState } from "react";
import { AlertTriangle, CircleCheck, CircleDashed, CircleX, Loader2 } from "lucide-react";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import { CaseResultDialog } from "./CaseResultDialog";
import { formatCost } from "./evalFormat";
import type { CaseRow } from "./runCases";

type Filter = "all" | "failed" | "passed";

/** Icon telling at a glance how a case went. */
const CaseIcon: React.FC<{ row: CaseRow; inProgress: boolean }> = ({ row, inProgress }) => {
  if (inProgress) return <Loader2 className="w-3.5 h-3.5 animate-spin text-zinc-500" aria-label="Running" />;
  if (row.passed === null) return <CircleDashed className="w-3.5 h-3.5 text-zinc-300" />;
  if (row.hasError) return <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />;
  return row.passed ? (
    <CircleCheck className="w-3.5 h-3.5 text-emerald-600" />
  ) : (
    <CircleX className="w-3.5 h-3.5 text-rose-600" />
  );
};

interface RunCasesTableProps {
  rows: CaseRow[];
  /** Attempts each case gets while the run is active; null once it is over. */
  activeAttempts: number | null;
}

/**
 * The cases of a run with their outcome; clicking one opens its attempts.
 */
export const RunCasesTable: React.FC<RunCasesTableProps> = ({ rows, activeAttempts }) => {
  // [Live Progress] A case still short of its attempts is shown as running until the run ends
  const inProgress = (row: CaseRow) => activeAttempts !== null && row.attempts.length < activeAttempts;
  const [filter, setFilter] = useState<Filter>("all");
  const [open, setOpen] = useState<CaseRow | null>(null);
  const failedCount = rows.filter((r) => r.passed === false).length;
  const shown = rows.filter((r) =>
    filter === "all" ? true : filter === "failed" ? r.passed === false : r.passed === true,
  );

  return (
    <div className="space-y-3">
      <TabsList>
        <TabsTrigger active={filter === "all"} onClick={() => setFilter("all")}>All ({rows.length})</TabsTrigger>
        <TabsTrigger active={filter === "failed"} onClick={() => setFilter("failed")}>Failed ({failedCount})</TabsTrigger>
        <TabsTrigger active={filter === "passed"} onClick={() => setFilter("passed")}>Passed</TabsTrigger>
      </TabsList>
      <div className="overflow-x-auto rounded-xl border border-zinc-200 bg-white">
        <table className="w-full text-xs">
          <thead className="border-b border-zinc-100 text-left text-zinc-500">
            <tr>
              <th className="w-8 px-3 py-2" aria-label="Outcome" />
              <th className="px-3 py-2 font-medium">Question</th>
              <th className="px-3 py-2 text-right font-medium">Attempts passed</th>
              <th className="px-3 py-2 text-right font-medium">Steps</th>
              <th className="px-3 py-2 text-right font-medium">Cost</th>
              <th className="px-3 py-2 font-medium">First failed check</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100">
            {shown.map((row) => {
              const failed = row.attempts.flatMap((a) => a.scores).find((s) => !s.passed);
              return (
                <tr
                  key={row.item.id}
                  onClick={() => row.attempts.length && setOpen(row)}
                  className={cn(row.attempts.length && "cursor-pointer hover:bg-zinc-50")}
                >
                  <td className="px-3 py-2"><CaseIcon row={row} inProgress={inProgress(row)} /></td>
                  <td className="max-w-md px-3 py-2"><span className="line-clamp-2 text-zinc-900">{row.item.input}</span></td>
                  <td className="px-3 py-2 text-right tabular-nums text-zinc-600">
                    {row.attempts.length
                      ? `${row.attempts.filter((a) => a.status === "passed").length}/${row.attempts.length}`
                      : inProgress(row) ? "Running…" : "–"}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums text-zinc-600">{row.avgSteps !== null ? row.avgSteps.toFixed(1) : "–"}</td>
                  <td className="px-3 py-2 text-right tabular-nums text-zinc-600">{row.attempts.length ? formatCost(row.costUsd) : "–"}</td>
                  <td className="max-w-56 px-3 py-2 text-zinc-500"><span className="line-clamp-1">{failed?.name ?? (row.hasError ? "Error" : "–")}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {open && <CaseResultDialog row={open} onClose={() => setOpen(null)} />}
    </div>
  );
};
