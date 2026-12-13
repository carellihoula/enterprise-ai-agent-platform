import React from "react";
import { ArrowRight, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useEvalAgentSummary, useEvalDatasets } from "@/hooks/useEvals";
import type { EvalRunBrief } from "@/types/eval";
import { PublishEvalReminder } from "./PublishEvalReminder";
import { RunsTable } from "./RunsTable";
import { VersionTrend } from "./VersionTrend";
import type { EvalScreen } from "./types";
import { useEvalScreen } from "./useEvalScreen";

interface AgentEvalsPanelProps {
  agentId: string;
  /** Switches the app to the Evaluations page. */
  onOpenEvaluations: () => void;
}

/** Finished runs grouped by dataset, keeping the newest-first order inside each group. */
function byDataset(history: EvalRunBrief[]): Map<string, EvalRunBrief[]> {
  const groups = new Map<string, EvalRunBrief[]>();
  for (const run of history) groups.set(run.dataset_id, [...(groups.get(run.dataset_id) ?? []), run]);
  return groups;
}

/**
 * Evaluations tab of the agent editor: draft against live, score per version, run history.
 */
export const AgentEvalsPanel: React.FC<AgentEvalsPanelProps> = ({ agentId, onOpenEvaluations }) => {
  const [, setScreen] = useEvalScreen();
  const datasets = useEvalDatasets(agentId);
  const summary = useEvalAgentSummary(agentId);
  const go = (screen: EvalScreen) => {
    setScreen(screen);
    onOpenEvaluations();
  };

  if (datasets.isLoading || summary.isLoading) return <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />;
  const history = summary.data?.history ?? [];
  const groups = byDataset(history);
  const datasetNames = Object.fromEntries((datasets.data ?? []).map((d) => [d.id, d.name]));

  return (
    <div className="space-y-5">
      <PublishEvalReminder agentId={agentId} />
      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-semibold text-zinc-700">Datasets</h3>
          <Button variant="ghost" size="sm" className="text-xs gap-1" onClick={() => go({ screen: "list" })}>
            Open Evaluations <ArrowRight className="w-3.5 h-3.5" />
          </Button>
        </div>
        {(datasets.data ?? []).length === 0 ? (
          <p className="rounded-xl border border-dashed border-zinc-300 px-4 py-6 text-center text-xs text-zinc-500">
            No dataset for this agent yet. Create one in Evaluations to test it before publishing.
          </p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {(datasets.data ?? []).map((dataset) => (
              <li key={dataset.id}>
                <button
                  type="button"
                  onClick={() => go({ screen: "dataset", datasetId: dataset.id, tab: "cases" })}
                  className="rounded-lg border border-zinc-200 px-3 py-1.5 text-xs text-zinc-700 hover:bg-zinc-50 cursor-pointer"
                >
                  {dataset.name} <span className="text-zinc-400">· {dataset.case_count}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
      {groups.size > 0 && (
        <section className="space-y-2">
          <h3 className="text-xs font-semibold text-zinc-700">Pass rate by version</h3>
          <div className="grid gap-2 sm:grid-cols-2">
            {[...groups].map(([datasetId, runs]) => (
              <VersionTrend
                key={datasetId}
                datasetName={datasetNames[datasetId] ?? "Deleted dataset"}
                runs={runs}
                onOpen={(runId) => go({ screen: "run", runId })}
              />
            ))}
          </div>
        </section>
      )}
      <section className="space-y-2">
        <h3 className="text-xs font-semibold text-zinc-700">Finished runs</h3>
        <RunsTable runs={history} datasetNames={datasetNames} onOpen={(runId) => go({ screen: "run", runId })} emptyText="No finished run yet." />
      </section>
    </div>
  );
};
