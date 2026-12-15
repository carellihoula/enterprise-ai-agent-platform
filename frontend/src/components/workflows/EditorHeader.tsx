"use client";

import React from "react";
import { ArrowLeft, Check, Loader2, Save, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface EditorHeaderProps {
  name: string;
  onNameChange: (name: string) => void;
  dirty: boolean;
  saving: boolean;
  error: string | null;
  onSave: () => void;
  onBack: () => void;
  onDelete: () => void;
}

/**
 * Top bar of the editor: back, name, save state and delete.
 */
export const EditorHeader: React.FC<EditorHeaderProps> = ({
  name,
  onNameChange,
  dirty,
  saving,
  error,
  onSave,
  onBack,
  onDelete,
}) => (
  <div className="flex items-center gap-3 border-b border-zinc-200 bg-white px-4 py-2.5">
    <Button
      variant="outline"
      size="sm"
      onClick={onBack}
      className="text-xs rounded-md border-zinc-200 text-zinc-700 hover:bg-zinc-50 hover:text-zinc-900 gap-1.5 shadow-none shrink-0"
    >
      <ArrowLeft className="w-3.5 h-3.5 text-zinc-400" />
      <span>Back to Workflows</span>
    </Button>
    <Input
      value={name}
      maxLength={200}
      onChange={(event) => onNameChange(event.target.value)}
      aria-label="Workflow name"
      className="h-8 max-w-sm border-transparent text-sm font-semibold shadow-none hover:border-zinc-200 focus-visible:border-zinc-300"
    />
    <div className="ml-auto flex items-center gap-2">
      {error ? (
        <span className="max-w-xs truncate text-[11px] text-rose-600" title={error}>
          {error}
        </span>
      ) : (
        <span className="flex items-center gap-1 text-[11px] text-zinc-400">
          {dirty ? (
            "Unsaved changes"
          ) : (
            <>
              <Check className="h-3 w-3" />
              Saved
            </>
          )}
        </span>
      )}
      <Button size="sm" className="h-8 text-xs" disabled={!dirty || saving} onClick={onSave}>
        {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
        Save
      </Button>
      <Button variant="ghost" size="sm" className="h-8 px-2 text-zinc-500 hover:text-rose-600" onClick={onDelete} aria-label="Delete workflow">
        <Trash2 className="h-3.5 w-3.5" />
      </Button>
    </div>
  </div>
);
