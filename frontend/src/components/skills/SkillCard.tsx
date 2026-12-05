import React from "react";
import { Eye, Pencil, Sparkles, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Skill } from "@/types/skill";

interface SkillCardProps {
  skill: Skill;
  onOpen: (skill: Skill) => void;
  onDelete: (skill: Skill) => void;
}

/**
 * One skill of the library, laid out like the agent cards: name and description on top, usage
 * information and the edit / delete actions in the footer.
 */
export const SkillCard: React.FC<SkillCardProps> = ({ skill, onOpen, onDelete }) => {
  const fileCount = skill.resources.length;

  return (
    <div className="flex flex-col justify-between rounded-lg border border-zinc-200 bg-white p-4 transition-colors hover:border-zinc-300">
      <div>
        <div className="mb-2.5 flex min-w-0 items-center gap-2.5">
          <div className="shrink-0 rounded-md border border-zinc-200 bg-zinc-50 p-2 text-zinc-700">
            <Sparkles className="h-4 w-4" />
          </div>
          <h3 className="truncate font-mono text-xs font-semibold text-zinc-900">{skill.name}</h3>
        </div>
        <p className="mb-3 line-clamp-3 text-xs leading-relaxed text-zinc-600">{skill.description}</p>
      </div>

      <div className="mt-auto flex items-center justify-between gap-2 border-t border-zinc-100 pt-2.5">
        <div className="flex items-center gap-2 font-mono text-[11px] text-zinc-400">
          <span>
            {skill.agent_count === 0
              ? "Not used yet"
              : `${skill.agent_count} agent${skill.agent_count === 1 ? "" : "s"}`}
          </span>
          {fileCount > 0 && (
            <span className="rounded bg-zinc-100 px-1.5 text-zinc-600">
              {fileCount} file{fileCount === 1 ? "" : "s"}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => onOpen(skill)}
            title={skill.can_edit ? "Edit skill" : "View skill"}
            aria-label={skill.can_edit ? `Edit ${skill.name}` : `View ${skill.name}`}
            className="h-6 w-6 rounded-md p-0 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
          >
            {skill.can_edit ? <Pencil className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
          </Button>
          {skill.can_edit && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => onDelete(skill)}
              title="Delete skill"
              aria-label={`Delete ${skill.name}`}
              className="h-6 w-6 rounded-md p-0 text-zinc-400 hover:bg-zinc-100 hover:text-rose-600"
            >
              <Trash2 className="h-3 w-3" />
            </Button>
          )}
        </div>
      </div>
    </div>
  );
};
