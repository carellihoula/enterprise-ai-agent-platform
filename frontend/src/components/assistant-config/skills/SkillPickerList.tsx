import React from "react";
import { Check } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Skill } from "@/types/skill";

interface SkillPickerListProps {
  skills: Skill[];
  selected: Set<string>;
  hasQuery: boolean;
  onToggle: (skill: Skill) => void;
}

/**
 * Searchable list of workspace skills with a checkbox per row, styled like the built-in tools
 * catalog of the agent configuration.
 */
export const SkillPickerList: React.FC<SkillPickerListProps> = ({ skills, selected, hasQuery, onToggle }) => (
  <div className="max-h-60 divide-y divide-zinc-100 overflow-y-auto rounded-lg border border-zinc-200 bg-white">
    {skills.length === 0 ? (
      <p className="px-3 py-2.5 text-xs text-zinc-500">
        {hasQuery ? "No skills match your search." : "No skills in this workspace yet."}
      </p>
    ) : (
      skills.map((skill) => {
        const active = selected.has(skill.id);
        return (
          <button
            key={skill.id}
            type="button"
            // [Focus] Keep the search field focused so the list stays open while picking
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => onToggle(skill)}
            aria-pressed={active}
            className={cn(
              "flex w-full cursor-pointer items-start justify-between gap-2 px-3 py-2 text-left transition-colors",
              active ? "bg-zinc-50" : "hover:bg-zinc-50/70",
            )}
          >
            <div className="min-w-0 space-y-0.5">
              <span className="block truncate font-mono text-xs font-medium text-zinc-900">{skill.name}</span>
              <p className="line-clamp-1 text-[11px] text-zinc-500">{skill.description}</p>
            </div>
            <span
              className={cn(
                "mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border",
                active ? "border-zinc-900 bg-zinc-900 text-white" : "border-zinc-300 bg-white",
              )}
            >
              {active && <Check className="h-3 w-3" />}
            </span>
          </button>
        );
      })
    )}
  </div>
);
