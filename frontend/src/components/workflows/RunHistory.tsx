"use client";

import React from "react";
import { History } from "lucide-react";
import { cn } from "@/lib/utils";
import type { WorkflowRunBrief, WorkflowStepStatus } from "@/types/workflow";
import { StepStatusIcon } from "./StepStatusIcon";
import { formatRunTime, RUN_STATUS_LABEL } from "./runFormat";

interface RunHistoryProps {
  runs: WorkflowRunBrief[];
  selectedId: string | null;
  onSelect: (runId: string) => void;
}

const ICON_STATUS: Record<string, WorkflowStepStatus> = {
  queued: "running",
  running: "running",
  completed: "completed",
  failed: "failed",
  cancelled: "skipped",
};

/**
 * Latest runs of the workflow; picking one shows it on the canvas and in the panel.
 */
export const RunHistory: React.FC<RunHistoryProps> = ({ runs, selectedId, onSelect }) => {
  if (runs.length === 0) return null;
  return (
    <div className="space-y-1.5">
      <p className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wide text-zinc-400">
        <History className="h-3 w-3" />
        History
      </p>
      <div className="space-y-1">
        {runs.map((run) => (
          <button
            key={run.id}
            type="button"
            onClick={() => onSelect(run.id)}
            className={cn(
              "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left hover:bg-zinc-50",
              run.id === selectedId && "bg-zinc-100 hover:bg-zinc-100",
            )}
          >
            <StepStatusIcon status={ICON_STATUS[run.status]} className="h-3.5 w-3.5" />
            <span className="min-w-0 flex-1 truncate text-[11px] text-zinc-700">{run.input}</span>
            <span className="shrink-0 text-[10px] text-zinc-400" title={RUN_STATUS_LABEL[run.status]}>
              {formatRunTime(run.created_at)}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
};
