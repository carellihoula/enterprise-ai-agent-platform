import React, { useState } from "react";
import { Bot, History, ListChecks, Loader2, Play, Settings2, Target, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useEvalDataset } from "@/hooks/useEvals";
import { BackButton } from "./BackButton";
import { CasesPanel } from "./CasesPanel";
import { CriteriaPanel } from "./CriteriaPanel";
import { LaunchRunDialog } from "./LaunchRunDialog";
import { RunsPanel } from "./RunsPanel";
import { SettingsPanel } from "./SettingsPanel";
import type { DatasetTab } from "./types";
import { useDatasetDeletion } from "./useDatasetDeletion";

interface DatasetPageProps {
  datasetId: string;
  tab: DatasetTab;
  onTabChange: (tab: DatasetTab) => void;
  onBack: () => void;
  onOpenRun: (runId: string) => void;
  onCompare: (runIds: string[]) => void;
}

/**
 * A dataset with its cases, criteria, runs and settings, and the button to run it.
 */
export const DatasetPage: React.FC<DatasetPageProps> = ({ datasetId, tab, onTabChange, onBack, onOpenRun, onCompare }) => {
  const { data: dataset, error, isLoading } = useEvalDataset(datasetId);
  const [launching, setLaunching] = useState(false);
  const deletion = useDatasetDeletion();

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-5xl space-y-5">
        {!dataset && (
          <div className="flex justify-end">
            <BackButton label="Back to Evaluations" onClick={onBack} />
          </div>
        )}
        {isLoading && <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />}
        {error && <p className="text-xs text-rose-600">{error.message}</p>}
        {dataset && (
          <>
            <header className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-end sm:justify-between">
              <div className="min-w-0">
                <h1 className="truncate text-xl sm:text-2xl font-bold text-zinc-900 tracking-tight">{dataset.name}</h1>
                <p className="mt-1 flex items-center gap-1.5 text-xs text-zinc-500">
                  <Bot className="w-3.5 h-3.5" /> {dataset.agent_name} · {dataset.case_count} case
                  {dataset.case_count === 1 ? "" : "s"} · revision {dataset.revision}
                </p>
                {dataset.description && <p className="mt-1 max-w-2xl text-xs text-zinc-500">{dataset.description}</p>}
              </div>
              <div className="flex shrink-0 gap-2">
                <BackButton label="Back to Evaluations" onClick={onBack} />
                {dataset.can_edit && (
                  <>
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label="Delete evaluation"
                      className="text-xs text-zinc-500 hover:text-rose-600"
                      onClick={() => deletion.askDelete(dataset, onBack)}
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </Button>
                    <Button size="sm" className="text-xs gap-1.5" onClick={() => setLaunching(true)}>
                      <Play className="w-3.5 h-3.5" /> Run
                    </Button>
                  </>
                )}
              </div>
            </header>
            <TabsList>
              <TabsTrigger active={tab === "cases"} onClick={() => onTabChange("cases")}>
                <ListChecks className="w-3.5 h-3.5" /> Cases ({dataset.case_count})
              </TabsTrigger>
              <TabsTrigger active={tab === "criteria"} onClick={() => onTabChange("criteria")}>
                <Target className="w-3.5 h-3.5" /> Criteria ({dataset.criteria.length})
              </TabsTrigger>
              <TabsTrigger active={tab === "runs"} onClick={() => onTabChange("runs")}>
                <History className="w-3.5 h-3.5" /> Runs
              </TabsTrigger>
              <TabsTrigger active={tab === "settings"} onClick={() => onTabChange("settings")}>
                <Settings2 className="w-3.5 h-3.5" /> Settings
              </TabsTrigger>
            </TabsList>
            {tab === "cases" && <CasesPanel dataset={dataset} />}
            {tab === "criteria" && <CriteriaPanel key={dataset.id} dataset={dataset} />}
            {tab === "runs" && <RunsPanel datasetId={dataset.id} canEdit={dataset.can_edit} onOpenRun={onOpenRun} onCompare={onCompare} />}
            {tab === "settings" && <SettingsPanel key={dataset.id} dataset={dataset} onDeleted={onBack} />}
            {launching && (
              <LaunchRunDialog
                dataset={dataset}
                onClose={() => setLaunching(false)}
                onLaunched={(runId) => {
                  setLaunching(false);
                  onOpenRun(runId);
                }}
              />
            )}
          </>
        )}
      </div>
      {deletion.dialog}
    </div>
  );
};
