"use client";

import React, { memo } from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";
import { AlertTriangle, Bot, CornerDownRight, Merge } from "lucide-react";
import { AgentAvatar } from "@/components/agent-avatar";
import { cn } from "@/lib/utils";
import type { WorkflowStepStatus } from "@/types/workflow";
import type { FlowNode } from "../graph";
import { StepStatusIcon } from "../StepStatusIcon";

const STATUS_STYLE: Partial<Record<WorkflowStepStatus, { card: string; pill: string; label: string }>> = {
  pending: { card: "border-zinc-200", pill: "bg-zinc-100 text-zinc-500", label: "Waiting" },
  running: { card: "border-blue-400 workflow-step-running", pill: "bg-blue-50 text-blue-700", label: "Running" },
  completed: { card: "border-emerald-400", pill: "bg-emerald-50 text-emerald-700", label: "Done" },
  failed: { card: "border-rose-400", pill: "bg-rose-50 text-rose-700", label: "Failed" },
  skipped: { card: "border-zinc-200 opacity-60", pill: "bg-zinc-100 text-zinc-500", label: "Skipped" },
};

/**
 * One agent step: the agent that runs it, its place in the chain and its instructions.
 */
export const AgentStepNode = memo(function AgentStepNode({ data, selected }: NodeProps<FlowNode>) {
  const status = data.runStatus ? STATUS_STYLE[data.runStatus] : undefined;
  const warning = !data.agent_id ? "Choose an agent" : data.unpublished ? "Agent not published" : null;
  const prompt = data.prompt?.trim();
  return (
    <div
      className={cn(
        "group w-[280px] rounded-2xl border bg-white shadow-[0_1px_3px_rgba(24,24,27,0.06),0_4px_12px_-4px_rgba(24,24,27,0.08)] transition-all",
        status ? status.card : "border-zinc-200 hover:border-zinc-300 hover:shadow-md",
        selected && "border-zinc-900 ring-4 ring-zinc-900/5",
      )}
    >
      <Handle type="target" position={Position.Top} />
      <div className="flex items-center gap-3 px-3.5 pb-2.5 pt-3.5">
        {data.agent_id ? (
          <AgentAvatar avatar={data.agentAvatar} size="md" />
        ) : (
          <span className="flex h-10 w-10 items-center justify-center rounded-lg border border-dashed border-zinc-300 text-zinc-400">
            <Bot className="h-[18px] w-[18px]" />
          </span>
        )}
        <div className="min-w-0 flex-1">
          <span className="inline-flex items-center rounded-md bg-zinc-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-zinc-500">
            {data.stepNumber ? `Step ${data.stepNumber}` : "Not linked"}
          </span>
          {(data.inputCount ?? 0) > 1 && (
            <span className="ml-1 inline-flex items-center gap-0.5 rounded-md bg-violet-50 px-1.5 py-0.5 text-[10px] font-medium text-violet-700">
              <Merge className="h-2.5 w-2.5" />
              Merges {data.inputCount}
            </span>
          )}
          <p className="mt-1 truncate text-[13px] font-semibold text-zinc-900">
            {data.agentName ?? "No agent yet"}
          </p>
        </div>
        {status && data.runStatus && (
          <span className={cn("flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium", status.pill)}>
            <StepStatusIcon status={data.runStatus} className="h-3 w-3" />
            {status.label}
          </span>
        )}
      </div>
      <div className="mx-3.5 mb-3 rounded-lg border border-zinc-100 bg-zinc-50/80 px-2.5 py-2">
        <p className="flex items-start gap-1.5 text-[11px] leading-snug text-zinc-600">
          <CornerDownRight className="mt-px h-3 w-3 shrink-0 text-zinc-400" />
          <span className={cn("line-clamp-2", !prompt && "italic text-zinc-400")}>
            {prompt || ((data.inputCount ?? 0) > 1 ? "Passes on all the answers it receives" : "Passes on the previous answer as is")}
          </span>
        </p>
      </div>
      {warning && (
        <div className="flex items-center gap-1.5 rounded-b-2xl border-t border-amber-100 bg-amber-50 px-3.5 py-1.5 text-[11px] font-medium text-amber-700">
          <AlertTriangle className="h-3 w-3" />
          {warning}
        </div>
      )}
      <Handle type="source" position={Position.Bottom} />
    </div>
  );
});
