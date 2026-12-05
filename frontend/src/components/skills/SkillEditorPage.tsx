"use client";

import React, { useState } from "react";
import { ArrowLeft, Check, Info, Loader2, Plus, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { MarkdownEditor } from "@/components/markdown-editor";
import type { Skill, SkillPayload, SkillResource } from "@/types/skill";
import { SkillResourcesEditor } from "./SkillResourcesEditor";
import { useFrontmatterSplit } from "./useFrontmatterSplit";

interface SkillEditorPageProps {
  /** Skill to edit; null creates a new one. */
  skill: Skill | null;
  onBack: () => void;
  onSave: (payload: SkillPayload) => Promise<unknown>;
}

const DESCRIPTION_MAX = 1024;
const INSTRUCTIONS_PLACEHOLDER =
  "# Meeting minutes\n\n1. List the attendees.\n2. Summarize each decision.\n3. End with action items: owner, task, due date.";

/**
 * Turns typed text into a valid skill name (lowercase letters, digits and hyphens).
 */
export function toSkillName(raw: string): string {
  return raw
    .toLowerCase()
    .replace(/[^a-z0-9-]+/g, "-")
    .replace(/-{2,}/g, "-")
    .replace(/^-/, "")
    .slice(0, 64);
}

/**
 * Full-page form to create or edit a skill, laid out like the agent configuration: name,
 * description (used by agents to decide when to load it), Markdown instructions and optional
 * files. Read-only for users who cannot edit the skill.
 */
export const SkillEditorPage: React.FC<SkillEditorPageProps> = ({ skill, onBack, onSave }) => {
  const readOnly = skill !== null && !skill.can_edit;
  const [name, setName] = useState(skill?.name ?? "");
  const [description, setDescription] = useState(skill?.description ?? "");
  const [instructions, setInstructions] = useState(skill?.instructions ?? "");
  const [resources, setResources] = useState<SkillResource[]>(skill?.resources ?? []);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // [Paste] A whole SKILL.md pasted in the editor fills the name and description fields
  const split = useFrontmatterSplit(
    instructions,
    (parsed) => {
      setName(parsed.name);
      setDescription(parsed.description);
      setInstructions(parsed.instructions);
    },
    !readOnly,
  );
  const cleanName = name.replace(/-+$/, "");
  const canSave = Boolean(cleanName && description.trim() && instructions.trim()) && !isSaving;
  const title = skill ? (readOnly ? `Skill: ${skill.name}` : `Edit Skill: ${skill.name}`) : "Create New Skill";

  const save = async () => {
    setIsSaving(true);
    setError(null);
    try {
      await onSave({ name: cleanName, description: description.trim(), instructions, resources });
      onBack();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save the skill");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-4xl space-y-8">
        <header className="flex flex-col items-start justify-between gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-center">
          <div>
            <h1 className="text-xl font-bold tracking-tight text-zinc-900 sm:text-2xl">{title}</h1>
            <p className="mt-1 text-xs text-zinc-500">
              Reusable instructions an agent loads when a request matches the description.
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={onBack} className="shrink-0 gap-1.5 text-xs shadow-none">
            <ArrowLeft className="h-3.5 w-3.5 text-zinc-400" />
            Back to Skills
          </Button>
        </header>

        <section className="space-y-4 border-b border-zinc-200 pb-6">
          <div className="space-y-1.5">
            <Label htmlFor="skill-name" className="text-xs text-zinc-700">Name</Label>
            <Input
              id="skill-name"
              value={name}
              readOnly={readOnly}
              onChange={(event) => setName(toSkillName(event.target.value))}
              placeholder="meeting-minutes"
              className="font-mono text-xs"
            />
            <p className="text-[11px] text-zinc-500">Lowercase letters, digits and hyphens. Unique in the workspace.</p>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="skill-description" className="text-xs text-zinc-700">Description</Label>
            <Textarea
              id="skill-description"
              value={description}
              readOnly={readOnly}
              maxLength={DESCRIPTION_MAX}
              // [One Line] Agents read the description as one line; pasted line breaks become spaces
              onChange={(event) => setDescription(event.target.value.replace(/\s*\r?\n\s*/g, " "))}
              onKeyDown={(event) => event.key === "Enter" && event.preventDefault()}
              placeholder="Write meeting minutes from raw notes, with decisions and action items."
              className="min-h-16 text-xs"
            />
            <p className="text-[11px] text-zinc-500">
              Say what the skill does and when to use it: agents only see this line until they load the skill.
              ({description.length}/{DESCRIPTION_MAX})
            </p>
          </div>
        </section>

        <section className="space-y-1.5 border-b border-zinc-200 pb-6">
          <Label className="text-xs text-zinc-700">Instructions (Markdown)</Label>
          <MarkdownEditor
            value={instructions}
            onChange={setInstructions}
            readOnly={readOnly}
            ariaLabel="Skill instructions"
            placeholder={INSTRUCTIONS_PLACEHOLDER}
            height="28rem"
          />
          {split.isReading && (
            <p className="flex items-center gap-1.5 text-[11px] text-zinc-500">
              <Loader2 className="h-3 w-3 animate-spin" />
              Reading the frontmatter...
            </p>
          )}
          {split.problem ? (
            <p className="flex items-start gap-1.5 text-[11px] text-amber-700">
              <TriangleAlert className="mt-0.5 h-3 w-3 shrink-0" />
              Frontmatter not applied: {split.problem}
            </p>
          ) : (
            split.notice && (
              <p className="flex items-center gap-1.5 text-[11px] text-zinc-600">
                <Info className="h-3 w-3 shrink-0" />
                {split.notice}
              </p>
            )
          )}
          {!split.notice && !split.problem && !readOnly && (
            <p className="text-[11px] text-zinc-500">
              Tip: paste a whole SKILL.md here; its name and description fill the fields above.
            </p>
          )}
        </section>

        <section className="border-b border-zinc-200 pb-6">
          <SkillResourcesEditor resources={resources} readOnly={readOnly} onChange={setResources} />
        </section>

        <footer className="flex items-center justify-end gap-2.5 pb-12">
          {error && <p className="mr-auto text-[11px] text-red-600">{error}</p>}
          <Button variant="outline" size="sm" onClick={onBack} className="text-xs">
            {readOnly ? "Back" : "Cancel"}
          </Button>
          {!readOnly && (
            <Button
              size="sm"
              disabled={!canSave}
              onClick={() => void save()}
              className="gap-1.5 bg-zinc-900 text-xs text-white hover:bg-zinc-800"
            >
              {isSaving ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : skill ? (
                <Check className="h-3.5 w-3.5" />
              ) : (
                <Plus className="h-3.5 w-3.5" />
              )}
              {skill ? "Save Changes" : "Create Skill"}
            </Button>
          )}
        </footer>
      </div>
    </div>
  );
};
