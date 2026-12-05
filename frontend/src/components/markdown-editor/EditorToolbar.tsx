import React from "react";
import {
  Bold,
  Code2,
  Eye,
  Heading2,
  Italic,
  Link2,
  List,
  ListOrdered,
  PenLine,
  Quote,
} from "lucide-react";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";

export type EditorMode = "edit" | "preview";

export type FormatAction = "bold" | "italic" | "heading" | "bullet" | "numbered" | "quote" | "code" | "link";

interface EditorToolbarProps {
  mode: EditorMode;
  onModeChange: (mode: EditorMode) => void;
  onFormat: (action: FormatAction) => void;
  canFormat: boolean;
  readOnly?: boolean;
}

const MODES: { id: EditorMode; label: string; icon: React.ElementType }[] = [
  { id: "edit", label: "Edit", icon: PenLine },
  { id: "preview", label: "Preview", icon: Eye },
];

const FORMATS: { id: FormatAction; label: string; icon: React.ElementType }[] = [
  { id: "bold", label: "Bold (Ctrl+B)", icon: Bold },
  { id: "italic", label: "Italic (Ctrl+I)", icon: Italic },
  { id: "heading", label: "Heading", icon: Heading2 },
  { id: "bullet", label: "Bulleted list", icon: List },
  { id: "numbered", label: "Numbered list", icon: ListOrdered },
  { id: "quote", label: "Quote", icon: Quote },
  { id: "code", label: "Code block", icon: Code2 },
  { id: "link", label: "Link (Ctrl+K)", icon: Link2 },
];

/**
 * Editor header: formatting buttons on the left, Edit / Preview switch on the right.
 */
export const EditorToolbar: React.FC<EditorToolbarProps> = ({
  mode,
  onModeChange,
  onFormat,
  canFormat,
  readOnly,
}) => (
  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 bg-white px-2 py-1.5">
    <div className="flex items-center gap-0.5">
      {!readOnly &&
        FORMATS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            title={label}
            aria-label={label}
            disabled={!canFormat}
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => onFormat(id)}
            className="rounded p-1.5 text-zinc-500 transition-colors hover:bg-zinc-200/70 hover:text-zinc-900 disabled:pointer-events-none disabled:opacity-30"
          >
            <Icon className="h-3.5 w-3.5" />
          </button>
        ))}
    </div>

    <TabsList aria-label="Editor view">
      {MODES.map(({ id, label, icon: Icon }) => (
        <TabsTrigger key={id} active={mode === id} onClick={() => onModeChange(id)} className="gap-1.5">
          <Icon className="h-3.5 w-3.5" />
          {label}
        </TabsTrigger>
      ))}
    </TabsList>
  </div>
);
