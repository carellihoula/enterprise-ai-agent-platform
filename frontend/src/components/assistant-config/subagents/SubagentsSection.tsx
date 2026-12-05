"use client";

import React, { useMemo } from "react";
import { GitFork, Loader2, Settings2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useSubagents } from "@/hooks/useSubagents";
import { ToolPickerSection, type ToolPickerItem } from "../tools";

interface SubagentsSectionProps {
  subagentIds: string[];
  onChange: (subagentIds: string[]) => void;
  /** Opens the Sub-agents page to create or edit sub-agents. */
  onOpenSubagents?: () => void;
}

/**
 * Sub-agents a chat agent may delegate tasks to, picked like built-in tools. Only their names
 * and descriptions enter the agent's prompt; a sub-agent runs when the agent delegates to it.
 */
export const SubagentsSection: React.FC<SubagentsSectionProps> = ({
  subagentIds,
  onChange,
  onOpenSubagents,
}) => {
  const { subagents, isLoading } = useSubagents();
  const items = useMemo<ToolPickerItem[]>(
    () =>
      subagents.map((sub) => ({
        name: sub.name,
        description: sub.description || "No description.",
        badge: sub.model?.model_name || undefined,
      })),
    [subagents],
  );
  // [Stale Ids] Ids of deleted sub-agents are not shown and are dropped by the server on save
  const selectedNames = useMemo(() => {
    const ids = new Set(subagentIds);
    return new Set(subagents.filter((sub) => ids.has(sub.id)).map((sub) => sub.name));
  }, [subagents, subagentIds]);

  const toggle = (item: ToolPickerItem) => {
    const sub = subagents.find((candidate) => candidate.name === item.name);
    if (!sub) return;
    onChange(
      subagentIds.includes(sub.id)
        ? subagentIds.filter((id) => id !== sub.id)
        : [...subagentIds, sub.id],
    );
  };

  return (
    <div className="space-y-5 border-b border-zinc-200 pb-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-zinc-900">Sub-agents</h2>
          <p className="mt-0.5 text-xs text-zinc-500">
            Agents this agent can hand a self-contained task to. They only see that task and
            return their result.
          </p>
        </div>
        {onOpenSubagents && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={onOpenSubagents}
            className="gap-1.5 border-zinc-200 text-xs text-zinc-700 shadow-none hover:bg-zinc-50"
          >
            <Settings2 className="h-3.5 w-3.5" />
            <span>Manage sub-agents</span>
          </Button>
        )}
      </div>

      {isLoading ? (
        <div className="flex items-center gap-2 py-2 text-xs text-zinc-500">
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
          <span>Loading sub-agents...</span>
        </div>
      ) : (
        <ToolPickerSection
          icon={GitFork}
          title="Workspace Sub-agents"
          items={items}
          selected={selectedNames}
          searchPlaceholder="Search sub-agents to add (e.g., research, sql)..."
          emptyCatalogMessage="No sub-agents yet. Create them on the Sub-agents page to attach them here."
          onToggle={toggle}
        />
      )}
    </div>
  );
};
