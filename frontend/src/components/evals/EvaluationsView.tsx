"use client";

import React, { useState } from "react";
import { Loader2, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useEvalDatasetMutations, useEvalDatasets } from "@/hooks/useEvals";
import { ComparePage } from "./ComparePage";
import { MultiComparePage } from "./MultiComparePage";
import { CreateDatasetDialog } from "./CreateDatasetDialog";
import { DatasetList } from "./DatasetList";
import { DatasetPage } from "./DatasetPage";
import { RunPage } from "./RunPage";
import type { EvalAgentOption } from "./types";
import { useDatasetDeletion } from "./useDatasetDeletion";
import { useEvalScreen } from "./useEvalScreen";

interface EvaluationsViewProps {
  agents: EvalAgentOption[];
}

/**
 * Evaluations page: golden datasets per agent, their runs, and comparisons between runs.
 */
export const EvaluationsView: React.FC<EvaluationsViewProps> = ({ agents }) => {
  const [screen, setScreen] = useEvalScreen();
  const datasets = useEvalDatasets();
  const { create } = useEvalDatasetMutations();
  const [creating, setCreating] = useState(false);
  const deletion = useDatasetDeletion();

  const openDataset = (datasetId: string | null, tab: "cases" | "runs" = "cases") =>
    setScreen(datasetId ? { screen: "dataset", datasetId, tab } : { screen: "list" });
  const compare = (baseId: string, targetId: string) => setScreen({ screen: "compare", baseId, targetId });
  const compareRuns = ([baseId, ...others]: string[]) =>
    setScreen(others.length === 1 ? { screen: "compare", baseId, targetId: others[0] } : { screen: "compareMany", runIds: [baseId, ...others] });
  const openRun = (runId: string) => setScreen({ screen: "run", runId });

  if (screen.screen === "dataset") {
    return (
      <DatasetPage
        datasetId={screen.datasetId}
        tab={screen.tab ?? "cases"}
        onTabChange={(tab) => setScreen({ ...screen, tab })}
        onBack={() => setScreen({ screen: "list" })}
        onOpenRun={openRun}
        onCompare={compareRuns}
      />
    );
  }
  if (screen.screen === "run") {
    return <RunPage runId={screen.runId} onBack={(id) => openDataset(id, "runs")} onCompare={compare} />;
  }
  if (screen.screen === "compareMany") {
    return <MultiComparePage runIds={screen.runIds} onBack={(id) => openDataset(id, "runs")} onOpenRun={openRun} />;
  }
  if (screen.screen === "compare") {
    return <ComparePage baseId={screen.baseId} targetId={screen.targetId} onBack={(id) => openDataset(id, "runs")} />;
  }

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-5xl space-y-6">
        <header className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-zinc-900 tracking-tight">Evaluations</h1>
            <p className="mt-1 max-w-2xl text-xs text-zinc-500">
              Test agents on golden datasets: rules on the answer and the trajectory, plus an LLM
              judge. Run the draft before publishing to catch regressions.
            </p>
          </div>
          <Button size="sm" className="text-xs gap-1.5" onClick={() => setCreating(true)}>
            <Plus className="w-3.5 h-3.5" /> New dataset
          </Button>
        </header>
        {datasets.isLoading && <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />}
        {datasets.error && <p className="text-xs text-rose-600">{datasets.error.message}</p>}
        {datasets.data && <DatasetList datasets={datasets.data} onOpen={(id) => openDataset(id)} onDelete={(d) => deletion.askDelete(d)} />}
        {deletion.dialog}
      </div>
      {creating && (
        <CreateDatasetDialog
          open
          onOpenChange={(open) => {
            if (!open) create.reset();
            setCreating(open);
          }}
          agents={agents}
          isCreating={create.isPending}
          error={create.error?.message ?? null}
          onCreate={(agentId, name) =>
            create.mutate(
              { agent_id: agentId, name, description: null, criteria: [], judge: null, repetitions: 1, allow_side_effect_tools: false },
              {
                onSuccess: (dataset) => {
                  setCreating(false);
                  openDataset(dataset.id);
                },
              },
            )
          }
        />
      )}
    </div>
  );
};
