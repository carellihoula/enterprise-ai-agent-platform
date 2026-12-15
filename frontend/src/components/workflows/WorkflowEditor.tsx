"use client";

import React from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useWorkflow } from "@/hooks/useWorkflows";
import type { WorkflowAgentOption } from "@/types/workflow";
import { WorkflowEditorBody } from "./WorkflowEditorBody";

interface WorkflowEditorProps {
  workflowId: string;
  agents: WorkflowAgentOption[];
  onBack: () => void;
  onOpenAgents?: () => void;
}

/**
 * Loads a workflow, then mounts its editor once so later refreshes keep unsaved edits.
 */
export const WorkflowEditor: React.FC<WorkflowEditorProps> = ({ workflowId, agents, onBack, onOpenAgents }) => {
  const workflow = useWorkflow(workflowId);
  if (workflow.isPending) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <Loader2 className="h-5 w-5 animate-spin text-zinc-400" />
      </div>
    );
  }
  if (!workflow.data) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-3">
        <p className="text-sm text-zinc-600">{workflow.error?.message ?? "This workflow could not be loaded."}</p>
        <Button variant="outline" size="sm" onClick={onBack}>
          Back to workflows
        </Button>
      </div>
    );
  }
  return (
    <WorkflowEditorBody
      key={workflowId}
      workflow={workflow.data}
      agents={agents}
      onBack={onBack}
      onOpenAgents={onOpenAgents}
    />
  );
};
