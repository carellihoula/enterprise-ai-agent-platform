"use client";

import React, { useState } from "react";
import { GitFork, Loader2, Plus } from "lucide-react";
import { AssistantConfigView } from "@/components/AssistantConfigView";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/toast";
import { useAuth } from "@/contexts/AuthContext";
import { useSubagents } from "@/hooks/useSubagents";
import type { Agent, AgentCreatePayload, AgentUpdatePayload } from "@/types/agent";
import type { ModelConfigState } from "@/types/chat";
import { DeleteSubagentDialog } from "./DeleteSubagentDialog";
import { SubagentCard } from "./SubagentCard";

interface SubagentsViewProps {
  /** Playground model settings, used as defaults for a new sub-agent. */
  config: ModelConfigState;
  onOpenModelsConfig?: () => void;
  onOpenSkills?: () => void;
}

type Mode = { view: "list" } | { view: "edit"; subagent: Agent | null };

const noop = () => undefined;

/**
 * Sub-agents page: the list of workspace sub-agents and their editor, which reuses the agent
 * configuration in sub-agent mode.
 */
export const SubagentsView: React.FC<SubagentsViewProps> = ({
  config,
  onOpenModelsConfig,
  onOpenSkills,
}) => {
  const { hasPermission } = useAuth();
  const { subagents, isLoading, createSubagent, updateSubagent, deleteSubagent, refreshSubagents } =
    useSubagents();
  const [mode, setMode] = useState<Mode>({ view: "list" });
  const [toDelete, setToDelete] = useState<Agent | null>(null);

  if (mode.view === "edit") {
    // [Fresh Copy] Read the edited sub-agent from the cache so version changes show at once
    const editing = mode.subagent
      ? subagents.find((item) => item.id === mode.subagent?.id) ?? mode.subagent
      : null;
    return (
      <AssistantConfigView
        kind="subagent"
        config={config}
        assistantToEdit={editing}
        onVersionsChanged={async () => {
          await refreshSubagents();
        }}
        onSaveConfig={noop}
        onNavigateToPlayground={() => setMode({ view: "list" })}
        onCreateAssistant={async (payload: AgentCreatePayload) => {
          await createSubagent(payload);
        }}
        onUpdateAssistant={async (id: string, payload: AgentUpdatePayload) => {
          await updateSubagent(id, payload);
        }}
        onOpenModelsConfig={onOpenModelsConfig}
        onOpenSkills={onOpenSkills}
      />
    );
  }

  const confirmDelete = async (subagent: Agent) => {
    try {
      await deleteSubagent(subagent.id);
      setToDelete(null);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not delete the sub-agent.");
    }
  };

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-col items-start justify-between gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center">
          <div>
            <h1 className="text-xl font-bold tracking-tight text-zinc-900 sm:text-2xl">
              Sub-agents
            </h1>
            <p className="mt-1 text-xs text-zinc-500">
              Specialists your agents hand tasks to. A sub-agent only sees its task, runs with its
              own tools and returns its result.
            </p>
          </div>
          {hasPermission("agents:write") && (
            <Button
              size="sm"
              onClick={() => setMode({ view: "edit", subagent: null })}
              className="gap-1.5 bg-zinc-900 text-xs text-white hover:bg-zinc-800"
            >
              <Plus className="h-3.5 w-3.5" />
              Create Sub-agent
            </Button>
          )}
        </div>

        {isLoading ? (
          <div className="flex items-center gap-2 py-8 text-xs text-zinc-500">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            Loading sub-agents...
          </div>
        ) : subagents.length === 0 ? (
          <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-zinc-200 py-12 text-center">
            <GitFork className="h-5 w-5 text-zinc-400" />
            <p className="text-sm font-medium text-zinc-800">No sub-agents yet</p>
            <p className="max-w-sm text-xs text-zinc-500">
              Create one, then attach it in an agent&apos;s configuration so the agent can
              delegate tasks to it.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {subagents.map((subagent) => (
              <SubagentCard
                key={subagent.id}
                subagent={subagent}
                onEdit={(item) => setMode({ view: "edit", subagent: item })}
                onDelete={setToDelete}
              />
            ))}
          </div>
        )}
      </div>

      <DeleteSubagentDialog
        subagent={toDelete}
        onCancel={() => setToDelete(null)}
        onConfirm={confirmDelete}
      />
    </div>
  );
};
