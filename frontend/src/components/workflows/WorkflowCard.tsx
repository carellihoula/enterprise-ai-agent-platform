"use client";

import React from "react";
import { AlertTriangle, GitBranch, Pencil, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { WorkflowStepStatus, WorkflowSummary } from "@/types/workflow";
import { StepStatusIcon } from "./StepStatusIcon";
import { formatRunTime, RUN_STATUS_LABEL } from "./runFormat";

interface WorkflowCardProps {
  workflow: WorkflowSummary;
  onOpen: (workflowId: string) => void;
  onDelete: (workflow: WorkflowSummary) => void;
}

const ICON_STATUS: Record<string, WorkflowStepStatus> = {
  queued: "running",
  running: "running",
  completed: "completed",
  failed: "failed",
  cancelled: "skipped",
};

/**
 * One workflow of the list, laid out like the agent and skill cards: name and description on
 * top, the last run and the edit / delete actions in the footer. The whole card opens the editor.
 */
export const WorkflowCard: React.FC<WorkflowCardProps> = ({ workflow, onOpen, onDelete }) => (
  <div
    role="button"
    tabIndex={0}
    onClick={() => onOpen(workflow.id)}
    onKeyDown={(event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        onOpen(workflow.id);
      }
    }}
    className="flex cursor-pointer flex-col rounded-xl border border-zinc-200 bg-white p-4 text-left shadow-xs transition-colors hover:border-zinc-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-300"
  >
    <div className="flex items-start gap-2.5">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-zinc-100 text-zinc-600">
        <GitBranch className="h-4 w-4" />
      </span>
      <div className="min-w-0">
        <p className="truncate text-sm font-semibold text-zinc-900">{workflow.name}</p>
        <p className="text-[11px] text-zinc-500">
          {workflow.step_count} {workflow.step_count === 1 ? "step" : "steps"}
        </p>
      </div>
    </div>
    <p className="mt-2 line-clamp-2 min-h-[2rem] text-xs text-zinc-500">
      {workflow.description || "No description."}
    </p>
    <div className="mt-3 flex items-center justify-between gap-2 border-t border-zinc-100 pt-2.5">
      <div className="flex min-w-0 items-center gap-1.5 text-[11px] text-zinc-500">
        {!workflow.runnable ? (
          <>
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-500" />
            Not ready to run
          </>
        ) : workflow.last_run ? (
          <>
            <StepStatusIcon status={ICON_STATUS[workflow.last_run.status]} className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate">
              {RUN_STATUS_LABEL[workflow.last_run.status]} · {formatRunTime(workflow.last_run.created_at)}
            </span>
          </>
        ) : (
          "Never run"
        )}
      </div>
      {/* [Events] The actions stop the click so it does not also open the card */}
      <div className="flex shrink-0 items-center gap-1" onClick={(event) => event.stopPropagation()}>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => onOpen(workflow.id)}
          title="Edit workflow"
          aria-label={`Edit ${workflow.name}`}
          className="h-6 w-6 cursor-pointer rounded-md p-0 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
        >
          <Pencil className="h-3 w-3" />
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => onDelete(workflow)}
          title="Delete workflow"
          aria-label={`Delete ${workflow.name}`}
          className="h-6 w-6 cursor-pointer rounded-md p-0 text-zinc-400 hover:bg-zinc-100 hover:text-rose-600"
        >
          <Trash2 className="h-3 w-3" />
        </Button>
      </div>
    </div>
  </div>
);
