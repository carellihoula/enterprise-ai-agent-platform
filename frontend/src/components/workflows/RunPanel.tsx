"use client";

import React, { useState } from "react";
import { AlertTriangle, Loader2, Play, Square } from "lucide-react";
import MarkdownRenderer from "@/components/MarkdownRenderer";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useWorkflowRunMutations } from "@/hooks/useWorkflows";
import { ACTIVE_WORKFLOW_RUN_STATUSES, type WorkflowRunBrief, type WorkflowRunDetail } from "@/types/workflow";
import { RunHistory } from "./RunHistory";
import { RunStepCard } from "./RunStepCard";
import { RUN_STATUS_LABEL } from "./runFormat";

interface RunPanelProps {
  workflowId: string;
  issues: string[];
  dirty: boolean;
  runs: WorkflowRunBrief[];
  run: WorkflowRunDetail | undefined;
  onSelectRun: (runId: string) => void;
  onSave: () => Promise<boolean>;
}

/**
 * Runs the workflow on a text and follows each step, then shows the result and past runs.
 */
export const RunPanel: React.FC<RunPanelProps> = ({ workflowId, issues, dirty, runs, run, onSelectRun, onSave }) => {
  const { launch, cancel } = useWorkflowRunMutations(workflowId);
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const active = !!run && ACTIVE_WORKFLOW_RUN_STATUSES.includes(run.status);
  const busy = launch.isPending || active;

  const start = async () => {
    setError(null);
    // [Saving] A run executes the saved chain, so pending edits are saved first
    if (dirty && !(await onSave())) return;
    try {
      const created = await launch.mutateAsync(input.trim());
      onSelectRun(created.id);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "The run could not start.");
    }
  };

  return (
    <div className="space-y-5 p-4">
      {!dirty && issues.length > 0 && (
        <div className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-3">
          {issues.map((issue) => (
            <p key={issue} className="flex items-start gap-1.5 text-[11px] text-amber-800">
              <AlertTriangle className="mt-px h-3 w-3 shrink-0" />
              {issue}
            </p>
          ))}
        </div>
      )}

      <div className="space-y-1.5">
        <Label className="text-xs font-medium text-zinc-700">Input</Label>
        <Textarea
          value={input}
          rows={5}
          maxLength={50000}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Paste the text the first step starts from, e.g. a customer email."
          className="text-xs leading-relaxed"
        />
        {error && <p className="text-xs text-rose-600">{error}</p>}
        <div className="flex gap-2">
          <Button size="sm" className="flex-1 text-xs" disabled={busy || !input.trim()} onClick={start}>
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {active ? "Running..." : dirty ? "Save and run" : "Run workflow"}
          </Button>
          {active && run && (
            <Button
              size="sm"
              variant="outline"
              className="text-xs"
              disabled={cancel.isPending}
              onClick={() => cancel.mutate(run.id)}
            >
              <Square className="h-3 w-3" />
              Stop
            </Button>
          )}
        </div>
      </div>

      {run && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold text-zinc-900">{RUN_STATUS_LABEL[run.status]}</p>
            <p className="text-[11px] text-zinc-400">
              {run.steps.filter((step) => step.status === "completed").length}/{run.steps.length} steps
            </p>
          </div>
          {run.error && <p className="text-xs text-rose-600">{run.error}</p>}
          <div className="space-y-1.5">
            {run.steps.map((step, index) => (
              <RunStepCard key={`${run.id}-${step.node_id}`} step={step} number={step.number ?? index + 1} />
            ))}
          </div>
          {run.output && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50/40 p-3">
              <p className="mb-1.5 text-[10px] font-medium uppercase tracking-wide text-emerald-700">Result</p>
              <div className="text-xs">
                <MarkdownRenderer content={run.output} />
              </div>
            </div>
          )}
        </div>
      )}

      <RunHistory runs={runs} selectedId={run?.id ?? null} onSelect={onSelectRun} />
    </div>
  );
};
