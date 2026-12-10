import React, { memo } from "react";
import {
  Bot,
  Code2,
  Sparkles,
  Cpu,
  Zap,
  Brain,
  Compass,
  Terminal,
  MessageSquare,
  Pencil,
  Trash2,
  Star,
  Lock,
  Users,
  Globe,
  Wrench,
  BookOpen,
  Network,
} from "lucide-react";
import { VersionStatusBadge } from "@/components/agent-versions";
import { Button } from "@/components/ui/button";
import { SimpleTooltip, Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useAuth } from "@/contexts/AuthContext";
import { cn } from "@/lib/utils";
import { AssistantCardProps } from "./types";

type CardAgent = AssistantCardProps["assistant"];

/**
 * Maps avatar string identifiers to Lucide React SVG components.
 */
export function getAssistantIcon(avatar?: string | null) {
  switch (avatar?.toLowerCase()) {
    case "code":
    case "code2":
      return <Code2 className="w-4 h-4 text-zinc-800" />;
    case "sparkles":
      return <Sparkles className="w-4 h-4 text-zinc-800" />;
    case "cpu":
      return <Cpu className="w-4 h-4 text-zinc-800" />;
    case "zap":
      return <Zap className="w-4 h-4 text-zinc-800" />;
    case "brain":
      return <Brain className="w-4 h-4 text-zinc-800" />;
    case "terminal":
      return <Terminal className="w-4 h-4 text-zinc-800" />;
    case "compass":
      return <Compass className="w-4 h-4 text-zinc-800" />;
    default:
      return <Bot className="w-4 h-4 text-zinc-800" />;
  }
}

/**
 * Icon and count for each kind of thing the agent can use (tools, skills, sub-agents); the
 * tooltip names it.
 */
const AgentCapabilities: React.FC<{ agent: CardAgent }> = ({ agent }) => {
  const items = [
    { icon: Wrench, count: agent.tools?.length ?? 0, label: "tool" },
    { icon: BookOpen, count: agent.skill_ids?.length ?? 0, label: "skill" },
    { icon: Network, count: agent.subagent_ids?.length ?? 0, label: "sub-agent" },
  ].filter((item) => item.count > 0);

  if (items.length === 0) {
    return <span className="text-[11px] text-zinc-400">No tools</span>;
  }
  return (
    <div className="flex items-center gap-1.5 min-w-0">
      {items.map(({ icon: Icon, count, label }) => (
        <Tooltip key={label}>
          <TooltipTrigger asChild>
            <span className="inline-flex items-center gap-1 h-6 px-2 rounded-md bg-zinc-50 ring-1 ring-inset ring-zinc-200 text-[11px] font-medium text-zinc-700 cursor-default">
              <Icon className="w-3 h-3 text-zinc-500" />
              <span className="tabular-nums">{count}</span>
            </span>
          </TooltipTrigger>
          <TooltipContent>
            {count} {label}
            {count === 1 ? "" : "s"}
          </TooltipContent>
        </Tooltip>
      ))}
    </div>
  );
};

/**
 * Who can use the agent, shown only in team workspaces where sharing matters.
 */
const VisibilityIcon: React.FC<{ visibility?: string }> = ({ visibility }) => {
  const [Icon, label] =
    visibility === "workspace_public"
      ? [Globe, "Everyone in the workspace"]
      : visibility === "shared" || visibility === "groups"
      ? [Users, "Shared with groups"]
      : [Lock, "Private"];
  return (
    <SimpleTooltip content={label}>
      <span className="text-zinc-400 shrink-0">
        <Icon className="w-3.5 h-3.5" />
      </span>
    </SimpleTooltip>
  );
};

/**
 * Agent card: identity, model, publication state, what it can use, and quick actions.
 */
const BaseAssistantCard: React.FC<AssistantCardProps> = ({
  assistant,
  isSelected = false,
  onSelect,
  onEdit,
  onDelete,
  onChatWithAssistant,
}) => {
  const { user, activeWorkspace, activeRole, hasPermission } = useAuth();
  const isPersonalWorkspace = !activeWorkspace || activeWorkspace.plan_tier === "personal";
  const isOrgAdmin = activeRole === "owner" || activeRole === "admin";
  const isAgentOwner = Boolean(user?.id && assistant.created_by === user.id);
  const canEdit = hasPermission("agents:write") && (isOrgAdmin || isAgentOwner);
  const canDelete = hasPermission("agents:delete") && (isOrgAdmin || isAgentOwner);
  const canChat = hasPermission("chat:run");
  const provider = assistant.model?.provider_id || assistant.provider_id || "groq";
  const modelName = assistant.model?.model_name || assistant.model_name || "default model";
  const creator = assistant.created_by_name || assistant.created_by_email;

  return (
    <div
      onClick={() => onSelect?.(assistant)}
      className={cn(
        "group flex flex-col gap-3 p-4 rounded-xl border bg-white cursor-pointer transition-all",
        isSelected
          ? "border-zinc-900 ring-1 ring-zinc-900"
          : "border-zinc-200 hover:border-zinc-300 hover:shadow-sm"
      )}
    >
      {/* Header: icon, name with status, model; edit and delete on the right */}
      <div className="flex items-start gap-3">
        <div className="flex items-center justify-center w-10 h-10 rounded-lg border border-zinc-200 bg-zinc-50 shrink-0">
          {getAssistantIcon(assistant.avatar)}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5 min-w-0">
            <h3 className="text-sm font-semibold text-zinc-900 truncate">{assistant.name}</h3>
            {assistant.is_default && (
              <Star
                className="w-3.5 h-3.5 fill-amber-400 text-amber-400 shrink-0"
                aria-label="Default agent"
              />
            )}
          </div>
          <div className="flex items-center gap-1.5 mt-1 min-w-0">
            <VersionStatusBadge
              activeVersionNumber={assistant.active_version_number}
              hasUnpublishedChanges={assistant.has_unpublished_changes}
            />
            <SimpleTooltip content={`${provider} / ${modelName}`}>
              <span className="text-[11px] text-zinc-500 truncate">{modelName}</span>
            </SimpleTooltip>
          </div>
        </div>

        {(canEdit || (canDelete && !assistant.is_default)) && (
          <div
            className="flex items-center gap-0.5 shrink-0 sm:opacity-0 sm:group-hover:opacity-100 sm:focus-within:opacity-100 transition-opacity"
            onClick={(e) => e.stopPropagation()}
          >
            {canEdit && (
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => onEdit?.(assistant)}
                    aria-label="Edit agent"
                    className="h-7 w-7 p-0 text-zinc-400 hover:text-zinc-800 hover:bg-zinc-100 rounded-md"
                  >
                    <Pencil className="w-3.5 h-3.5" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Edit agent</TooltipContent>
              </Tooltip>
            )}
            {canDelete && !assistant.is_default && (
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => onDelete?.(assistant)}
                    aria-label="Delete agent"
                    className="h-7 w-7 p-0 text-zinc-400 hover:text-rose-600 hover:bg-rose-50 rounded-md"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Delete agent</TooltipContent>
              </Tooltip>
            )}
          </div>
        )}
      </div>

      <p className="text-[13px] text-zinc-600 line-clamp-2 leading-relaxed min-h-[2.6rem]">
        {assistant.description ||
          assistant.instructions ||
          assistant.system_prompt ||
          "No description yet."}
      </p>

      {/* Footer: capabilities (and sharing in team workspaces), chat action */}
      <div className="flex items-center justify-between gap-3 pt-3 mt-auto border-t border-zinc-100">
        <div className="flex items-center gap-3 min-w-0">
          {!isPersonalWorkspace && <VisibilityIcon visibility={assistant.visibility} />}
          <AgentCapabilities agent={assistant} />
          {!isPersonalWorkspace && creator && (
            <span className="text-[11px] text-zinc-400 truncate">by {creator}</span>
          )}
        </div>
        {canChat && (
          <Button
            size="sm"
            onClick={(e) => {
              e.stopPropagation();
              onChatWithAssistant?.(assistant);
            }}
            className="h-7 px-3 bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-medium rounded-lg gap-1.5 shrink-0"
          >
            <MessageSquare className="w-3.5 h-3.5" />
            Chat
          </Button>
        )}
      </div>
    </div>
  );
};

// [Performance] Memoize to localize re-renders to only the selected/deselected cards
export const AssistantCard = memo(BaseAssistantCard, (prev, next) => {
  return (
    prev.assistant.id === next.assistant.id &&
    prev.assistant.name === next.assistant.name &&
    prev.assistant.updated_at === next.assistant.updated_at &&
    prev.assistant.active_version_number === next.assistant.active_version_number &&
    prev.assistant.has_unpublished_changes === next.assistant.has_unpublished_changes &&
    prev.isSelected === next.isSelected
  );
});
