import React, { useMemo } from "react";
import { GitCompare, Loader2, ShieldAlert, Square, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import { useEvalRun, useEvalRunMutations } from "@/hooks/useEvals";
import { BackButton } from "./BackButton";
import { RunCasesTable } from "./RunCasesTable";
import { RunStatusBadge } from "./RunStatusBadge";
import { RunSummaryCards } from "./RunSummaryCards";
import { formatTimestamp } from "./evalFormat";
import { caseRows } from "./runCases";

interface RunPageProps {
  runId: string;
  onBack: (datasetId: string | null) => void;
  onCompare: (baseId: string, targetId: string) => void;
}

/**
 * One run: its progress or results, and a comparison with the live version's run.
 */
export const RunPage: React.FC<RunPageProps> = ({ runId, onBack, onCompare }) => {
  const { data: run, error, isLoading } = useEvalRun(runId);
  const { cancel, remove } = useEvalRunMutations();
  const confirm = useConfirmDialog();
  const rows = useMemo(() => (run ? caseRows(run) : []), [run]);
  const active = run?.status === "queued" || run?.status === "running";

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-5xl space-y-5">
        {!run && (
          <div className="flex justify-end">
            <BackButton label="Back to Evaluations" onClick={() => onBack(null)} />
          </div>
        )}
        {isLoading && <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />}
        {error && <p className="text-xs text-rose-600">{error.message}</p>}
        {run && (
          <>
            <header className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="text-xl sm:text-2xl font-bold text-zinc-900 tracking-tight">
                    {run.agent_name} · {run.target_label}
                  </h1>
                  <RunStatusBadge run={run} />
                </div>
                <p className="mt-1 text-xs text-zinc-500">
                  {run.dataset_name} · {run.repetitions} attempt{run.repetitions === 1 ? "" : "s"} per case ·
                  started {formatTimestamp(run.created_at)}
                  {run.created_by_name ? ` by ${run.created_by_name}` : ""}
                </p>
                {run.allow_side_effect_tools && (
                  <p className="mt-1 flex items-center gap-1 text-xs text-amber-700">
                    <ShieldAlert className="w-3.5 h-3.5" /> Tools that change data were allowed.
                  </p>
                )}
              </div>
              <div className="flex shrink-0 gap-2">
                <BackButton label="Back to Dataset" onClick={() => onBack(run.dataset_id)} />
                {run.baseline_run_id && run.status === "completed" && (
                  <Button variant="outline" size="sm" className="text-xs gap-1.5" onClick={() => onCompare(run.baseline_run_id as string, run.id)}>
                    <GitCompare className="w-3.5 h-3.5" /> Compare with live
                  </Button>
                )}
                {active && run.can_edit && (
                  <Button variant="outline" size="sm" className="text-xs gap-1.5" disabled={cancel.isPending} onClick={() => cancel.mutate(run.id)}>
                    <Square className="w-3.5 h-3.5 fill-rose-600 text-rose-600" /> Stop
                  </Button>
                )}
                {!active && run.can_edit && (
                  <Button
                    variant="outline"
                    size="sm"
                    aria-label="Delete run"
                    className="text-xs text-zinc-500 hover:text-rose-600"
                    onClick={() =>
                      confirm.ask({
                        title: `Delete the ${run.target_label} run?`,
                        description:
                          "Its results and scores are removed. The cost history in Usage is kept. This cannot be undone.",
                        onConfirm: async () => {
                          await remove.mutateAsync(run.id);
                          onBack(run.dataset_id);
                        },
                      })
                    }
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </Button>
                )}
              </div>
            </header>
            {active && (
              <div className="space-y-1.5">
                <div className="h-1.5 overflow-hidden rounded-full bg-zinc-100">
                  <div className="h-full bg-sky-500 transition-all" style={{ width: `${run.total ? (run.done / run.total) * 100 : 0}%` }} />
                </div>
                <p className="text-xs text-zinc-500">
                  {run.done} of {run.total} attempts done. You can leave this page; the run continues.
                </p>
              </div>
            )}
            {run.error && (
              <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">{run.error}</p>
            )}
            {!active && (run.summary.attempts ?? 0) > 0 && <RunSummaryCards run={run} />}
            <RunCasesTable
              rows={rows}
              activeAttempts={active && run.cases.length ? Math.round(run.total / run.cases.length) : null}
            />
          </>
        )}
      </div>
      {confirm.dialog}
    </div>
  );
};
