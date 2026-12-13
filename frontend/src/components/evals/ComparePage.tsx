import React, { useState } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useEvalComparison } from "@/hooks/useEvals";
import { BackButton } from "./BackButton";
import { ComparisonRow } from "./ComparisonRow";
import { StatTile } from "./StatTile";
import { formatCost, formatRate, rateTone } from "./evalFormat";

interface ComparePageProps {
  baseId: string;
  targetId: string;
  onBack: (datasetId: string | null) => void;
}

/**
 * Two runs of a dataset case by case: regressions first, both answers side by side.
 */
export const ComparePage: React.FC<ComparePageProps> = ({ baseId, targetId, onBack }) => {
  const { data, error, isLoading } = useEvalComparison(baseId, targetId);
  const [changedOnly, setChangedOnly] = useState(true);
  const cases = (data?.cases ?? []).filter(
    (entry) => !changedOnly || !entry.change.startsWith("unchanged"),
  );

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-6xl space-y-5">
        {!data && (
          <div className="flex justify-end">
            <BackButton label="Back to Evaluations" onClick={() => onBack(null)} />
          </div>
        )}
        {isLoading && <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />}
        {error && <p className="text-xs text-rose-600">{error.message}</p>}
        {data && (
          <>
            <header className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <h1 className="text-xl sm:text-2xl font-bold text-zinc-900 tracking-tight">
                  {data.base.target_label} → {data.target.target_label}
                </h1>
                <p className="mt-1 text-xs text-zinc-500">
                  Reference on the left, compared run on the right. A case regresses when it passed
                  most attempts before and fails most of them now.
                </p>
              </div>
              <BackButton label="Back to Dataset" onClick={() => onBack(data.base.dataset_id)} />
            </header>
            {!data.same_dataset && (
              <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                <AlertTriangle className="mt-px w-3.5 h-3.5 shrink-0" />
                The dataset changed between these runs: some differences come from edited cases or
                criteria, not from the agent.
              </div>
            )}
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <StatTile label="Regressions" value={data.regressions} valueClassName={data.regressions ? "text-rose-700" : undefined} />
              <StatTile label="Fixed" value={data.fixed} valueClassName={data.fixed ? "text-emerald-700" : undefined} />
              <StatTile
                label="Pass rate"
                value={<span className={rateTone(data.target.summary.pass_rate)}>{formatRate(data.target.summary.pass_rate)}</span>}
                hint={`was ${formatRate(data.base.summary.pass_rate)}`}
              />
              <StatTile label="Cost" value={formatCost(data.target.summary.cost_usd)} hint={`was ${formatCost(data.base.summary.cost_usd)}`} />
            </div>
            <TabsList>
              <TabsTrigger active={changedOnly} onClick={() => setChangedOnly(true)}>Changes</TabsTrigger>
              <TabsTrigger active={!changedOnly} onClick={() => setChangedOnly(false)}>All cases ({data.cases.length})</TabsTrigger>
            </TabsList>
            {cases.length === 0 ? (
              <p className="rounded-xl border border-dashed border-zinc-300 px-4 py-8 text-center text-xs text-zinc-500">
                No case changed outcome between these runs.
              </p>
            ) : (
              <ul className="divide-y divide-zinc-100 rounded-xl border border-zinc-200 bg-white">
                {cases.map((entry) => (
                  <ComparisonRow key={entry.case_id} entry={entry} />
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </div>
  );
};
