"use client";

import React, { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import MarkdownRenderer from "@/components/MarkdownRenderer";
import type { WorkflowRunStep } from "@/types/workflow";
import { StepStatusIcon } from "./StepStatusIcon";
import { formatLatency } from "./runFormat";

interface RunStepCardProps {
  step: WorkflowRunStep;
  number: number;
}

/**
 * One step of a run: its status, and on demand what it received and answered.
 */
export const RunStepCard: React.FC<RunStepCardProps> = ({ step, number }) => {
  const [open, setOpen] = useState(step.status === "failed");
  const latency = formatLatency(step.latency_ms);
  const hasDetail = Boolean(step.input || step.output || step.error);
  return (
    <div className="rounded-lg border border-zinc-200 bg-white">
      <button
        type="button"
        onClick={() => hasDetail && setOpen((value) => !value)}
        className="flex w-full items-center gap-2 px-3 py-2 text-left"
      >
        <StepStatusIcon status={step.status} />
        <span className="min-w-0 flex-1 truncate text-xs">
          <span className="text-zinc-400">Step {number} · </span>
          <span className="font-medium text-zinc-900">{step.agent_name}</span>
        </span>
        {latency && <span className="text-[11px] tabular-nums text-zinc-400">{latency}</span>}
        {hasDetail &&
          (open ? <ChevronDown className="h-3.5 w-3.5 text-zinc-400" /> : <ChevronRight className="h-3.5 w-3.5 text-zinc-400" />)}
      </button>
      {open && (
        <div className="space-y-2 border-t border-zinc-100 px-3 py-2.5">
          {step.error && <p className="text-xs text-rose-600">{step.error}</p>}
          {step.input && (
            <div>
              <p className="mb-1 text-[10px] font-medium uppercase tracking-wide text-zinc-400">Received</p>
              <p className="max-h-32 overflow-y-auto whitespace-pre-wrap rounded bg-zinc-50 p-2 text-[11px] text-zinc-600">
                {step.input}
              </p>
            </div>
          )}
          {step.output && (
            <div>
              <p className="mb-1 text-[10px] font-medium uppercase tracking-wide text-zinc-400">Answered</p>
              <div className="max-h-64 overflow-y-auto text-xs">
                <MarkdownRenderer content={step.output} />
              </div>
            </div>
          )}
          {step.limit_reached && (
            <p className="text-[11px] text-amber-700">The agent reached one of its run limits on this step.</p>
          )}
        </div>
      )}
    </div>
  );
};
