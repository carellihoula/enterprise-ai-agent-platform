"use client";

import React, { useState } from "react";
import { Loader2, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, type ConfirmRequest } from "@/components/ui/confirm-dialog";
import { useAuth } from "@/contexts/AuthContext";
import { useWorkflowMutations, useWorkflows } from "@/hooks/useWorkflows";
import { useViewState } from "@/lib/viewStateStore";
import type { WorkflowAgentOption, WorkflowSummary } from "@/types/workflow";
import { CreateWorkflowDialog } from "./CreateWorkflowDialog";
import { WorkflowEditor } from "./WorkflowEditor";
import { WorkflowList } from "./WorkflowList";

interface WorkflowsViewProps {
  agents: WorkflowAgentOption[];
  onOpenAgents?: () => void;
}

/**
 * Workflows page: the list of workflows, or the editor of the open one.
 */
export const WorkflowsView: React.FC<WorkflowsViewProps> = ({ agents, onOpenAgents }) => {
  const { activeWorkspaceId } = useAuth();
  // [Navigation] The open workflow survives a trip to another page and back
  const [openId, setOpenId] = useViewState<string | null>(`workflows:${activeWorkspaceId ?? "none"}:open`, null);
  const workflows = useWorkflows();
  const { create, remove } = useWorkflowMutations();
  const [creating, setCreating] = useState(false);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);

  if (openId) {
    return (
      <WorkflowEditor workflowId={openId} agents={agents} onBack={() => setOpenId(null)} onOpenAgents={onOpenAgents} />
    );
  }

  const startCreating = () => {
    create.reset();
    setCreating(true);
  };

  const askDelete = (workflow: WorkflowSummary) =>
    setConfirm({
      title: `Delete ${workflow.name}?`,
      description: "The workflow and its run history are deleted. The agents it uses are not affected.",
      confirmLabel: "Delete",
      onConfirm: () => remove.mutateAsync(workflow.id),
    });

  return (
    <div className="flex-1 overflow-y-auto bg-zinc-50/50">
      <div className="mx-auto max-w-6xl px-8 py-8">
        <div className="mb-6 flex items-center justify-between border-b border-zinc-200 pb-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-zinc-900">Workflows</h1>
            <p className="mt-0.5 text-xs text-zinc-500">Link agents into a flow: one after the other, or several at the same time.</p>
          </div>
          {(workflows.data?.length ?? 0) > 0 && (
            <Button size="sm" onClick={startCreating}>
              <Plus className="h-3.5 w-3.5" />
              New workflow
            </Button>
          )}
        </div>
        {workflows.isPending ? (
          <div className="flex justify-center py-16">
            <Loader2 className="h-5 w-5 animate-spin text-zinc-400" />
          </div>
        ) : workflows.error ? (
          <p className="text-sm text-rose-600">{workflows.error.message}</p>
        ) : (
          <WorkflowList workflows={workflows.data} onOpen={setOpenId} onDelete={askDelete} onCreate={startCreating} />
        )}
      </div>
      <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />
      <CreateWorkflowDialog
        key={creating ? "open" : "closed"}
        open={creating}
        onOpenChange={setCreating}
        isCreating={create.isPending}
        error={create.error?.message ?? null}
        onCreate={(name, description) =>
          create.mutate(
            { name, description },
            {
              onSuccess: (workflow) => {
                setCreating(false);
                setOpenId(workflow.id);
              },
            },
          )
        }
      />
    </div>
  );
};
