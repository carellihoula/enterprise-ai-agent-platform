"use client";

import React from "react";
import { ArrowRight, Bot, GitBranch, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { WorkflowSummary } from "@/types/workflow";
import { WorkflowCard } from "./WorkflowCard";

interface WorkflowListProps {
  workflows: WorkflowSummary[];
  onOpen: (workflowId: string) => void;
  onDelete: (workflow: WorkflowSummary) => void;
  onCreate: () => void;
}

/**
 * Workflows of the workspace as cards, or an explanation when there is none yet.
 */
export const WorkflowList: React.FC<WorkflowListProps> = ({ workflows, onOpen, onDelete, onCreate }) => {
  if (workflows.length === 0) {
    return (
      <div className="mx-auto mt-16 max-w-md rounded-xl border border-dashed border-zinc-300 bg-white p-8 text-center">
        <span className="mx-auto flex h-10 w-10 items-center justify-center rounded-xl bg-zinc-100 text-zinc-600">
          <GitBranch className="h-5 w-5" />
        </span>
        <h2 className="mt-3 text-sm font-semibold text-zinc-900">Link your agents</h2>
        <p className="mt-1 text-xs leading-relaxed text-zinc-500">
          A workflow passes a text through several agents: for example one summarizes a request,
          two others list its pros and its risks at the same time, a last one writes the
          recommendation. Run it on any text and follow each step.
        </p>
        <div className="mt-4 flex items-center justify-center gap-1.5 text-[11px] text-zinc-400">
          <span className="rounded-full border border-zinc-200 px-2 py-0.5">Start</span>
          <ArrowRight className="h-3 w-3" />
          <span className="flex items-center gap-1 rounded-full border border-zinc-200 px-2 py-0.5">
            <Bot className="h-3 w-3" /> Agent
          </span>
          <ArrowRight className="h-3 w-3" />
          <span className="flex flex-col gap-0.5">
            <span className="flex items-center gap-1 rounded-full border border-zinc-200 px-2 py-0.5">
              <Bot className="h-3 w-3" /> Agent
            </span>
            <span className="flex items-center gap-1 rounded-full border border-zinc-200 px-2 py-0.5">
              <Bot className="h-3 w-3" /> Agent
            </span>
          </span>
          <ArrowRight className="h-3 w-3" />
          <span className="rounded-full border border-zinc-200 px-2 py-0.5">Result</span>
        </div>
        <Button size="sm" className="mt-5 text-xs" onClick={onCreate}>
          <Plus className="h-3.5 w-3.5" />
          Create your first workflow
        </Button>
      </div>
    );
  }
  return (
    <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
      {workflows.map((workflow) => (
        <WorkflowCard key={workflow.id} workflow={workflow} onOpen={onOpen} onDelete={onDelete} />
      ))}
    </div>
  );
};
