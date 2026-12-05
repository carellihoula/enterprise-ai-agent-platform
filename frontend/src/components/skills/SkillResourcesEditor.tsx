import React, { useRef } from "react";
import { FileText, Plus, Trash2, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { MarkdownEditor } from "@/components/markdown-editor";
import type { SkillResource } from "@/types/skill";

interface SkillResourcesEditorProps {
  resources: SkillResource[];
  readOnly?: boolean;
  onChange: (resources: SkillResource[]) => void;
}

const MAX_FILES = 20;

/**
 * Files of a skill (templates, examples, reference sheets): typed in or loaded from text files.
 * The agent lists them when it loads the skill and reads one only when it needs it.
 */
export const SkillResourcesEditor: React.FC<SkillResourcesEditorProps> = ({ resources, readOnly, onChange }) => {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const patch = (index: number, change: Partial<SkillResource>) =>
    onChange(resources.map((item, i) => (i === index ? { ...item, ...change } : item)));

  const addFiles = async (files: FileList) => {
    const loaded = await Promise.all(
      Array.from(files).map(async (file) => ({ filename: file.name, content: await file.text() })),
    );
    onChange([...resources, ...loaded].slice(0, MAX_FILES));
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <Label className="text-xs text-zinc-700">Files ({resources.length})</Label>
        {!readOnly && (
          <div className="flex gap-1.5">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".md,.txt,.json,.csv,.yaml,.yml,.html,.xml"
              className="hidden"
              onChange={(event) => {
                if (event.target.files?.length) void addFiles(event.target.files);
                event.target.value = "";
              }}
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={resources.length >= MAX_FILES}
              onClick={() => fileInputRef.current?.click()}
              className="h-7 gap-1.5 text-[11px]"
            >
              <Upload className="h-3 w-3" />
              Upload text file
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={resources.length >= MAX_FILES}
              onClick={() => onChange([...resources, { filename: `file-${resources.length + 1}.md`, content: "" }])}
              className="h-7 gap-1.5 text-[11px]"
            >
              <Plus className="h-3 w-3" />
              Add file
            </Button>
          </div>
        )}
      </div>
      <p className="text-[11px] text-zinc-500">
        Optional templates, examples or reference sheets. The agent reads a file only when the instructions need it.
      </p>

      {resources.map((resource, index) => (
        <div key={index} className="space-y-1.5 rounded-md border border-zinc-200 p-2.5">
          <div className="flex items-center gap-2">
            <FileText className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
            <Input
              value={resource.filename}
              readOnly={readOnly}
              onChange={(event) => patch(index, { filename: event.target.value })}
              aria-label="File name"
              className="h-7 font-mono text-xs"
            />
            {!readOnly && (
              <button
                type="button"
                onClick={() => onChange(resources.filter((_, i) => i !== index))}
                aria-label={`Remove ${resource.filename}`}
                className="rounded p-1 text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-rose-600"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
          {/\.(md|markdown)$/i.test(resource.filename) ? (
            <MarkdownEditor
              value={resource.content}
              onChange={(content) => patch(index, { content })}
              readOnly={readOnly}
              ariaLabel={`Content of ${resource.filename}`}
              height="11rem"
            />
          ) : (
            <Textarea
              value={resource.content}
              readOnly={readOnly}
              onChange={(event) => patch(index, { content: event.target.value })}
              aria-label={`Content of ${resource.filename}`}
              className="min-h-24 font-mono text-xs"
            />
          )}
        </div>
      ))}
    </div>
  );
};
