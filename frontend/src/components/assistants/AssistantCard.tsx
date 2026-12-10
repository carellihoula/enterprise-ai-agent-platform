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
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { cn } from "@/lib/utils";
import { AssistantCardProps } from "./types";

/**
 * Lists what an agent can use, for the card footer: tools, skills and sub-agents.
 *
 * Args:
 *   assistant (Assistant): Agent shown on the card.
 *
 * Returns:
 *   string[]: Tags such as "2 tools", "1 skill", "3 sub-agents"; empty counts are left out.
 */
function capabilityTags(assistant: AssistantCardProps["assistant"]): string[] {
  const counts: Array<[number, string, string]> = [
    [assistant.tools?.length ?? 0, "tool", "tools"],
    [assistant.skill_ids?.length ?? 0, "skill", "skills"],
    [assistant.subagent_ids?.length ?? 0, "sub-agent", "sub-agents"],
  ];
  return counts
    .filter(([count]) => count > 0)
    .map(([count, one, many]) => `${count} ${count === 1 ? one : many}`);
}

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
 * Clean GitHub-styled assistant card displaying persona, model attribution, and actions.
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

  return (
    <div
      onClick={() => onSelect?.(assistant)}
      className={cn(
        "flex flex-col justify-between p-4 rounded-lg border transition-colors cursor-pointer bg-white group",
        isSelected
          ? "border-zinc-900 ring-1 ring-zinc-900"
          : "border-zinc-200 hover:border-zinc-300",
      )}
    >
      <div>
        {/* Header: Icon, Name & Default Badge */}
        <div className="flex items-start justify-between gap-3 mb-2.5">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="p-2 rounded-md border border-zinc-200 bg-zinc-50 shrink-0">
              {getAssistantIcon(assistant.avatar)}
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h3 className="text-xs font-semibold text-zinc-900 truncate">
                  {assistant.name}
                </h3>
                {assistant.is_default && (
                  <span className="inline-flex items-center gap-1 text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-zinc-100 text-zinc-800 border border-zinc-200 font-medium shrink-0">
                    <Star className="w-2.5 h-2.5 fill-zinc-800 text-zinc-800" />
                    Default
                  </span>
                )}
                {!isPersonalWorkspace && (
                  assistant.visibility === "workspace_public" ? (
                    <span className="inline-flex items-center gap-1 text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-zinc-50 text-zinc-600 border border-zinc-200 shrink-0">
                      <Globe className="w-2.5 h-2.5" />
                      Org
                    </span>
                  ) : assistant.visibility === "shared" || assistant.visibility === "groups" ? (
                    <span className="inline-flex items-center gap-1 text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-zinc-50 text-zinc-600 border border-zinc-200 shrink-0">
                      <Users className="w-2.5 h-2.5" />
                      Shared
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-zinc-50 text-zinc-500 border border-zinc-200 shrink-0">
                      <Lock className="w-2.5 h-2.5" />
                      Private
                    </span>
                  )
                )}
              </div>
              <p className="text-[11px] font-mono text-zinc-400 mt-0.5">
                {assistant.model?.provider_id || assistant.provider_id || "groq"} / {assistant.model?.model_name || assistant.model_name || "default model"}
                {(assistant.created_by_name || assistant.created_by_email) && (
                  <span className="ml-2 text-zinc-400">
                    · by {assistant.created_by_name || assistant.created_by_email}
                  </span>
                )}
              </p>
            </div>
          </div>

          {(canEdit || (canDelete && !assistant.is_default)) && (
            <div className="flex items-center gap-0.5 shrink-0" onClick={(e) => e.stopPropagation()}>
              {canEdit && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => onEdit?.(assistant)}
                  title="Edit assistant"
                  className="h-6 w-6 p-0 text-zinc-400 hover:text-zinc-700 hover:bg-zinc-100 rounded-md"
                >
                  <Pencil className="w-3 h-3" />
                </Button>
              )}

              {canDelete && !assistant.is_default && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => onDelete?.(assistant)}
                  title="Delete assistant"
                  className="h-6 w-6 p-0 text-zinc-400 hover:text-rose-600 hover:bg-zinc-100 rounded-md"
                >
                  <Trash2 className="w-3 h-3" />
                </Button>
              )}
            </div>
          )}
        </div>

        {/* Description & System Prompt Snippet */}
        <p className="text-xs text-zinc-600 line-clamp-2 leading-relaxed mb-3">
          {assistant.description || assistant.instructions || assistant.system_prompt || "No custom instructions configured."}
        </p>
      </div>

      {/* Footer: Metadata Tags & Chat Button */}
      <div className="pt-2.5 border-t border-zinc-100 flex items-center justify-between gap-2 mt-auto">
        <div className="flex items-center gap-2 text-[11px] font-mono text-zinc-400">
          <span>T: {assistant.model?.temperature ?? assistant.temperature ?? 0.7}</span>
          {capabilityTags(assistant).map((tag) => (
            <span key={tag} className="px-1.5 py-0.2 bg-zinc-100 rounded text-zinc-600">
              {tag}
            </span>
          ))}
        </div>

        <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
          {canChat && (
            <Button
              size="sm"
              onClick={() => onChatWithAssistant?.(assistant)}
              className="h-6 px-2.5 bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-medium rounded-md gap-1 transition-colors"
            >
              <MessageSquare className="w-3 h-3 text-white" />
              <span>Chat</span>
            </Button>
          )}
        </div>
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
    prev.isSelected === next.isSelected
  );
});
