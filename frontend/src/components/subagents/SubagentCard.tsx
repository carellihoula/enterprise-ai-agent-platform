import React, { memo } from "react";
import { Clock, Pencil, Repeat, Trash2, Wrench } from "lucide-react";
import { Button } from "@/components/ui/button";
import { getAssistantIcon } from "@/components/assistants";
import { useAuth } from "@/contexts/AuthContext";
import { DEFAULT_SUBAGENT_SETTINGS, type Agent } from "@/types/agent";
import { VersionStatusBadge } from "@/components/agent-versions";
import { SimpleTooltip } from "@/components/ui/tooltip";

interface SubagentCardProps {
  subagent: Agent;
  onEdit: (subagent: Agent) => void;
  onDelete: (subagent: Agent) => void;
}

/** A sub-agent: what it is used for, its model, tools and run limits. */
const BaseSubagentCard: React.FC<SubagentCardProps> = ({ subagent, onEdit, onDelete }) => {
  const { user, activeRole, hasPermission } = useAuth();
  const isOwnerOrAdmin =
    activeRole === "owner" || activeRole === "admin" || subagent.created_by === user?.id;
  const canEdit = hasPermission("agents:write") && isOwnerOrAdmin;
  const canDelete = hasPermission("agents:delete") && isOwnerOrAdmin;
  const settings = subagent.subagent_settings ?? DEFAULT_SUBAGENT_SETTINGS;
  const toolCount = (subagent.tools?.length ?? 0) + (subagent.skill_ids?.length ?? 0);

  return (
    <div className="flex flex-col justify-between rounded-lg border border-zinc-200 bg-white p-4 transition-colors hover:border-zinc-300">
      <div>
        <div className="mb-2.5 flex items-center gap-2.5">
          <div className="shrink-0 rounded-md border border-zinc-200 bg-zinc-50 p-2">
            {getAssistantIcon(subagent.avatar)}
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 min-w-0">
              <h3 className="truncate text-xs font-semibold text-zinc-900">{subagent.name}</h3>
              <VersionStatusBadge
                activeVersionNumber={subagent.active_version_number}
                hasUnpublishedChanges={subagent.has_unpublished_changes}
              />
            </div>
            <p className="mt-0.5 truncate font-mono text-[12px] text-zinc-400">
              {subagent.model?.provider_id} / {subagent.model?.model_name}
            </p>
          </div>
        </div>
        <p className="line-clamp-2 text-xs text-zinc-600">{subagent.description}</p>
      </div>

      <div className="mt-3 flex items-center justify-between gap-2 border-t border-zinc-100 pt-3">
        <div className="flex items-center gap-3 font-mono text-[12px] text-zinc-500">
          <SimpleTooltip content="Tools and skills">
            <span className="flex items-center gap-1">
              <Wrench className="h-3 w-3" />
              {toolCount}
            </span>
          </SimpleTooltip>
          <SimpleTooltip content="Maximum steps">
            <span className="flex items-center gap-1">
              <Repeat className="h-3 w-3" />
              {settings.max_steps}
            </span>
          </SimpleTooltip>
          <SimpleTooltip content="Time limit">
            <span className="flex items-center gap-1">
              <Clock className="h-3 w-3" />
              {settings.timeout_seconds}s
            </span>
          </SimpleTooltip>
        </div>
        <div className="flex items-center gap-1">
          {canEdit && (
            <Button
              type="button"
              size="icon"
              variant="ghost"
              aria-label={`Edit ${subagent.name}`}
              className="h-7 w-7 text-zinc-500 hover:text-zinc-900"
              onClick={() => onEdit(subagent)}
            >
              <Pencil className="h-3.5 w-3.5" />
            </Button>
          )}
          {canDelete && (
            <Button
              type="button"
              size="icon"
              variant="ghost"
              aria-label={`Delete ${subagent.name}`}
              className="h-7 w-7 text-zinc-500 hover:text-red-600"
              onClick={() => onDelete(subagent)}
            >
              <Trash2 className="h-3.5 w-3.5" />
            </Button>
          )}
        </div>
      </div>
    </div>
  );
};

export const SubagentCard = memo(BaseSubagentCard);
