"use client";

import React, { useRef, useState } from "react";
import { FileUp, Loader2, Plus, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useSkills } from "@/hooks/useSkills";
import type { Skill, SkillPayload } from "@/types/skill";
import { DeleteSkillDialog } from "./DeleteSkillDialog";
import { SkillCard } from "./SkillCard";
import { SkillEditorPage } from "./SkillEditorPage";

type EditorState = { open: false } | { open: true; skill: Skill | null };

/**
 * Skills page: the workspace library of reusable instructions that agents load on demand.
 * Skills are created or edited on a full page (like the agent configuration) or imported from
 * SKILL.md files, then attached in each agent's configuration.
 */
export const SkillsView: React.FC = () => {
  const { skills, isLoading, error, createSkill, updateSkill, importSkill, deleteSkill } = useSkills();
  const [editor, setEditor] = useState<EditorState>({ open: false });
  const [toDelete, setToDelete] = useState<Skill | null>(null);
  const [importError, setImportError] = useState<string | null>(null);
  const [isImporting, setIsImporting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const importFiles = async (files: FileList) => {
    setIsImporting(true);
    setImportError(null);
    for (const file of Array.from(files)) {
      try {
        await importSkill(file);
      } catch (err) {
        setImportError(`${file.name}: ${err instanceof Error ? err.message : "import failed"}`);
      }
    }
    setIsImporting(false);
  };

  const save = (payload: SkillPayload) =>
    editor.open && editor.skill ? updateSkill(editor.skill.id, payload) : createSkill(payload);

  if (editor.open) {
    return (
      <SkillEditorPage
        key={editor.skill?.id ?? "new"}
        skill={editor.skill}
        onBack={() => setEditor({ open: false })}
        onSave={save}
      />
    );
  }

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-5xl space-y-6">
        <header className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="flex items-center gap-2 text-lg font-semibold tracking-tight text-zinc-900">
              <Sparkles className="h-4 w-4" />
              Skills
            </h1>
            <p className="mt-1 max-w-2xl text-xs text-zinc-500">
              Reusable instructions for specific tasks. An agent only sees each skill&apos;s name and description,
              and loads the full instructions when a request needs them. Attach skills in an agent&apos;s configuration.
            </p>
          </div>
          <div className="flex shrink-0 gap-2">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".md,.markdown"
              className="hidden"
              onChange={(event) => {
                if (event.target.files?.length) void importFiles(event.target.files);
                event.target.value = "";
              }}
            />
            <Button
              variant="outline"
              size="sm"
              disabled={isImporting}
              onClick={() => fileInputRef.current?.click()}
              className="h-8 gap-1.5 text-xs"
            >
              {isImporting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileUp className="h-3.5 w-3.5" />}
              Import SKILL.md
            </Button>
            <Button
              size="sm"
              onClick={() => setEditor({ open: true, skill: null })}
              className="h-8 gap-1.5 bg-zinc-900 text-xs text-white hover:bg-zinc-800"
            >
              <Plus className="h-3.5 w-3.5" />
              New skill
            </Button>
          </div>
        </header>

        {importError && <p className="text-[11px] text-red-600">{importError}</p>}
        {error && <p className="text-[11px] text-red-600">{error}</p>}

        {isLoading ? (
          <div className="flex justify-center py-12">
            <Loader2 className="h-5 w-5 animate-spin text-zinc-400" />
          </div>
        ) : skills.length === 0 ? (
          <div className="rounded-lg border border-dashed border-zinc-300 px-6 py-12 text-center">
            <p className="text-sm font-medium text-zinc-800">No skills yet</p>
            <p className="mx-auto mt-1 max-w-md text-xs text-zinc-500">
              Create one, or import a SKILL.md file: a Markdown file whose frontmatter has a name and a description.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {skills.map((skill) => (
              <SkillCard
                key={skill.id}
                skill={skill}
                onOpen={(item) => setEditor({ open: true, skill: item })}
                onDelete={setToDelete}
              />
            ))}
          </div>
        )}
      </div>

      <DeleteSkillDialog
        skill={toDelete}
        onClose={() => setToDelete(null)}
        onConfirm={(skill) => deleteSkill(skill.id)}
      />
    </div>
  );
};
