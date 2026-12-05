"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { Loader2, Search, Settings2, Sparkles, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useSkills } from "@/hooks/useSkills";
import type { Skill } from "@/types/skill";
import { SkillPickerList } from "./SkillPickerList";

interface SkillsSectionProps {
  skillIds: string[];
  onChange: (skillIds: string[]) => void;
  onOpenSkills?: () => void;
}

/**
 * Skills section of the agent configuration, styled like the built-in tools picker: selected
 * skills appear as removable chips; typing in the field or clicking it opens the catalog to pick
 * more. Only the names and descriptions of selected skills enter the agent's prompt.
 */
export const SkillsSection: React.FC<SkillsSectionProps> = ({ skillIds, onChange, onOpenSkills }) => {
  const { skills, isLoading } = useSkills();
  const [query, setQuery] = useState("");
  const [isOpen, setIsOpen] = useState(false);
  const pickerRef = useRef<HTMLDivElement>(null);
  const selected = useMemo(() => new Set(skillIds), [skillIds]);
  // [Stale Ids] Ids of deleted skills are not shown and are dropped by the server on save
  const chosen = skills.filter((skill) => selected.has(skill.id));
  const needle = query.trim().toLowerCase();
  const results = needle
    ? skills.filter((skill) => `${skill.name} ${skill.description}`.toLowerCase().includes(needle))
    : skills;

  // [Close] Clicking anywhere outside the field and the list hides the catalog
  useEffect(() => {
    if (!isOpen) return;
    const onPointerDown = (event: MouseEvent) => {
      if (!pickerRef.current?.contains(event.target as Node)) setIsOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [isOpen]);

  const toggle = (skill: Skill) => {
    onChange(selected.has(skill.id) ? skillIds.filter((id) => id !== skill.id) : [...skillIds, skill.id]);
    if (needle) setQuery("");
  };

  return (
    <div className="space-y-5 border-b border-zinc-200 pb-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-zinc-900">Skills</h2>
          <p className="mt-0.5 text-xs text-zinc-500">
            Reusable instructions the agent loads only when a request matches their description.
          </p>
        </div>
        {onOpenSkills && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={onOpenSkills}
            className="shrink-0 gap-1.5 border-zinc-200 text-xs text-zinc-700 shadow-none hover:bg-zinc-50"
          >
            <Settings2 className="h-3.5 w-3.5" />
            Manage skills
          </Button>
        )}
      </div>

      {isLoading ? (
        <div className="flex items-center gap-2 py-2 text-xs text-zinc-500">
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
          Loading skills...
        </div>
      ) : (
        <div ref={pickerRef} className="space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-700">
              <Sparkles className="h-3.5 w-3.5 text-zinc-500" />
              <span>Workspace Skills</span>
              <Badge variant="secondary" className="text-[10px]">
                {chosen.length}/{skills.length}
              </Badge>
            </div>
            <button
              type="button"
              onClick={() => setIsOpen((open) => !open)}
              className="cursor-pointer rounded px-2 py-1 text-xs font-medium text-zinc-600 underline hover:bg-zinc-100 hover:text-zinc-900"
            >
              {isOpen ? "Hide catalog" : `Browse all (${skills.length})`}
            </button>
          </div>

          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-zinc-400" />
            <Input
              type="text"
              value={query}
              onFocus={() => setIsOpen(true)}
              onChange={(event) => {
                setQuery(event.target.value);
                setIsOpen(true);
              }}
              onKeyDown={(event) => event.key === "Escape" && setIsOpen(false)}
              placeholder="Search skills to add (e.g., minutes, contract, report)..."
              aria-label="Search skills"
              className="h-8 pl-8 text-xs"
            />
          </div>

          {chosen.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {chosen.map((skill) => (
                <Badge key={skill.id} variant="secondary" className="gap-1 pr-1.5 font-mono text-[11px] font-medium">
                  <span>{skill.name}</span>
                  <button
                    type="button"
                    onClick={() => toggle(skill)}
                    aria-label={`Remove skill ${skill.name}`}
                    className="cursor-pointer rounded-full p-0.5 hover:bg-zinc-300/70"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </Badge>
              ))}
            </div>
          )}

          {isOpen && (
            <SkillPickerList skills={results} selected={selected} hasQuery={needle.length > 0} onToggle={toggle} />
          )}
        </div>
      )}
    </div>
  );
};
