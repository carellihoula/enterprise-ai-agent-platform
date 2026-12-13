import React, { useState } from "react";
import { GitCompare, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import { useEvalRunMutations, useEvalRuns } from "@/hooks/useEvals";
import type { EvalRunBrief } from "@/types/eval";
import { RunsTable } from "./RunsTable";

const MAX_COMPARED = 4;

interface RunsPanelProps {
  datasetId: string;
  /** Whether the caller may delete runs. */
  canEdit: boolean;
  onOpenRun: (runId: string) => void;
  /** Opens the comparison of the ticked runs, oldest first. */
  onCompare: (runIds: string[]) => void;
}

/**
 * Run history of a dataset; ticked runs can be compared (2 to 4) or deleted together.
 */
export const RunsPanel: React.FC<RunsPanelProps> = ({ datasetId, canEdit, onOpenRun, onCompare }) => {
  const runs = useEvalRuns(datasetId);
  const [selected, setSelected] = useState<string[]>([]);
  const { remove, removeMany } = useEvalRunMutations();
  const confirm = useConfirmDialog();
  const list = runs.data ?? [];
  const askDelete = (run: EvalRunBrief) =>
    confirm.ask({
      title: `Delete the ${run.target_label} run?`,
      description: "Its results and scores are removed. The cost history in Usage is kept. This cannot be undone.",
      onConfirm: async () => {
        await remove.mutateAsync(run.id);
        setSelected((prev) => prev.filter((id) => id !== run.id));
      },
    });

  const toggle = (runId: string) =>
    setSelected((prev) => (prev.includes(runId) ? prev.filter((id) => id !== runId) : [...prev, runId]));
  const toggleAll = (checked: boolean) =>
    setSelected(checked ? list.filter((run) => run.status !== "queued" && run.status !== "running").map((run) => run.id) : []);
  const askDeleteSelected = () =>
    confirm.ask({
      title: `Delete ${selected.length} run${selected.length === 1 ? "" : "s"}?`,
      description: "Their results and scores are removed. The cost history in Usage is kept. This cannot be undone.",
      confirmLabel: `Delete ${selected.length} run${selected.length === 1 ? "" : "s"}`,
      onConfirm: async () => {
        await removeMany.mutateAsync(selected);
        setSelected([]);
      },
    });
  const canCompare = selected.length >= 2 && selected.length <= MAX_COMPARED;
  const compare = () => {
    // [Chronology] The oldest run is the reference, so changes read as before → after
    const ids = list.filter((run) => selected.includes(run.id)).reverse().map((run) => run.id);
    if (ids.length >= 2) onCompare(ids);
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-zinc-500">
          {selected.length > MAX_COMPARED
            ? `${selected.length} runs selected. Compare works with ${MAX_COMPARED} runs at most.`
            : `Tick 2 to ${MAX_COMPARED} runs to compare them case by case; the oldest is the reference.`}
        </p>
        <div className="flex shrink-0 gap-2">
          {canEdit && selected.length > 0 && (
            <Button
              variant="outline"
              size="sm"
              className="text-xs gap-1.5 text-rose-600 hover:bg-rose-50 hover:text-rose-700"
              onClick={askDeleteSelected}
            >
              <Trash2 className="w-3.5 h-3.5" /> Delete ({selected.length})
            </Button>
          )}
          <Button variant="outline" size="sm" className="text-xs gap-1.5" disabled={!canCompare} onClick={compare}>
            <GitCompare className="w-3.5 h-3.5" /> Compare{canCompare ? ` (${selected.length})` : ""}
          </Button>
        </div>
      </div>
      {runs.error ? (
        <p className="text-xs text-rose-600">{runs.error.message}</p>
      ) : (
        <RunsTable
          runs={list}
          selected={selected}
          onToggleSelect={toggle}
          onToggleAll={toggleAll}
          onOpen={onOpenRun}
          onDelete={canEdit ? askDelete : undefined}
          emptyText={runs.isLoading ? "Loading runs…" : "No run yet. Start one with Run."}
        />
      )}
      {confirm.dialog}
    </div>
  );
};
