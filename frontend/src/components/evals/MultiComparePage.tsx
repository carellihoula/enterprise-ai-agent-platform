import React, { useMemo, useState } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useEvalComparisons } from "@/hooks/useEvals";
import { BackButton } from "./BackButton";
import { MultiCompareTable } from "./MultiCompareTable";
import { StatTile } from "./StatTile";
import { formatCost, formatRate, rateTone } from "./evalFormat";
import { comparisonGrid } from "./multiCompare";

interface MultiComparePageProps {
  /** Oldest first: the first run is the reference. */
  runIds: string[];
  onBack: (datasetId: string | null) => void;
  onOpenRun: (runId: string) => void;
}

/**
 * Three runs or more of a dataset side by side, each compared with the oldest one.
 */
export const MultiComparePage: React.FC<MultiComparePageProps> = ({ runIds, onBack, onOpenRun }) => {
  const [referenceId, ...otherIds] = runIds;
  const { data, error, isLoading } = useEvalComparisons(referenceId, otherIds);
  const [changedOnly, setChangedOnly] = useState(true);
  const rows = useMemo(() => (data ? comparisonGrid(data) : []), [data]);
  const shown = rows.filter((row) => !changedOnly || row.changed);
  const runs = data ? [data[0].base, ...data.map((comparison) => comparison.target)] : [];
  const datasetId = data?.[0].base.dataset_id ?? null;

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-6xl space-y-5">
        <header className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-zinc-900 tracking-tight">
              {runs.length ? runs.map((run) => run.target_label).join(" · ") : "Comparison"}
            </h1>
            <p className="mt-1 text-xs text-zinc-500">
              Every run is compared with the oldest one, the reference. A case regresses when it passed
              most attempts in the reference and fails most of them in that run.
            </p>
          </div>
          <BackButton label={datasetId ? "Back to Dataset" : "Back to Evaluations"} onClick={() => onBack(datasetId)} />
        </header>
        {isLoading && <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />}
        {error && <p className="text-xs text-rose-600">{error.message}</p>}
        {data && (
          <>
            {data.some((comparison) => !comparison.same_dataset) && (
              <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                <AlertTriangle className="mt-px w-3.5 h-3.5 shrink-0" />
                Some runs used a different version of the cases or criteria, so not every difference comes from the agent.
              </div>
            )}
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {runs.map((run, index) => {
                const comparison = index > 0 ? data[index - 1] : null;
                return (
                  <button key={run.id} type="button" onClick={() => onOpenRun(run.id)} className="text-left cursor-pointer">
                    <StatTile
                      label={index === 0 ? `${run.target_label} · reference` : run.target_label}
                      value={<span className={rateTone(run.summary.pass_rate)}>{formatRate(run.summary.pass_rate)}</span>}
                      hint={
                        comparison
                          ? `${comparison.regressions} regression${comparison.regressions === 1 ? "" : "s"} · ${comparison.fixed} fixed · ${formatCost(run.summary.cost_usd)}`
                          : `pass rate · ${formatCost(run.summary.cost_usd)}`
                      }
                    />
                  </button>
                );
              })}
            </div>
            <TabsList>
              <TabsTrigger active={changedOnly} onClick={() => setChangedOnly(true)}>Changes</TabsTrigger>
              <TabsTrigger active={!changedOnly} onClick={() => setChangedOnly(false)}>All cases ({rows.length})</TabsTrigger>
            </TabsList>
            {shown.length === 0 ? (
              <p className="rounded-xl border border-dashed border-zinc-300 px-4 py-8 text-center text-xs text-zinc-500">
                No case changed outcome against the reference.
              </p>
            ) : (
              <MultiCompareTable runs={runs} rows={shown} />
            )}
          </>
        )}
      </div>
    </div>
  );
};
