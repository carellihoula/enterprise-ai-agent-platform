"use client";

import React, { useState } from "react";
import { Loader2, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { GenericModal } from "@/components/ui/generic-modal";
import type { Agent } from "@/types/agent";

interface DeleteSubagentDialogProps {
  subagent: Agent | null;
  onCancel: () => void;
  onConfirm: (subagent: Agent) => Promise<void>;
}

/** Confirms deleting a sub-agent, which also removes it from every agent using it. */
export const DeleteSubagentDialog: React.FC<DeleteSubagentDialogProps> = ({
  subagent,
  onCancel,
  onConfirm,
}) => {
  const [isDeleting, setIsDeleting] = useState(false);

  const confirm = async () => {
    if (!subagent) return;
    setIsDeleting(true);
    try {
      await onConfirm(subagent);
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <GenericModal
      isOpen={subagent !== null}
      onClose={onCancel}
      title={`Delete ${subagent?.name ?? "sub-agent"}?`}
      description="Agents that delegate to it will no longer be able to. This cannot be undone."
      icon={<Trash2 className="h-4 w-4 text-red-600" />}
      footer={
        <>
          <Button type="button" size="sm" variant="outline" onClick={onCancel} disabled={isDeleting}>
            Cancel
          </Button>
          <Button
            type="button"
            size="sm"
            variant="destructive"
            onClick={confirm}
            disabled={isDeleting}
            className="gap-1.5"
          >
            {isDeleting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Delete
          </Button>
        </>
      }
    >
      <p className="text-xs text-zinc-600">
        Its configuration and knowledge base files are deleted with it. Workspace skills and
        MCP servers are kept.
      </p>
    </GenericModal>
  );
};
