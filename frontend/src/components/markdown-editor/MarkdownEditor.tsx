"use client";

import React, { useCallback, useState } from "react";
import dynamic from "next/dynamic";
import type { EditorView } from "@codemirror/view";
import { Loader2 } from "lucide-react";
import { MarkdownRenderer } from "@/components/MarkdownRenderer";
import { cn } from "@/lib/utils";
import { EditorMode, EditorToolbar, FormatAction } from "./EditorToolbar";
import { insertCodeBlock, insertLink, toggleLinePrefix, wrapSelection } from "./formatting";

// [Client Only] CodeMirror measures the DOM, so it is never rendered on the server
const CodeMirrorPane = dynamic(() => import("./CodeMirrorPane"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full items-center justify-center">
      <Loader2 className="h-4 w-4 animate-spin text-zinc-400" />
    </div>
  ),
});

interface MarkdownEditorProps {
  value: string;
  onChange: (value: string) => void;
  readOnly?: boolean;
  placeholder?: string;
  ariaLabel?: string;
  /** Height of the editing area, e.g. "16rem". */
  height?: string;
  defaultMode?: EditorMode;
  className?: string;
}

/**
 * VS Code-like Markdown editor: a CodeMirror editor with a formatting toolbar and keyboard
 * shortcuts, and a Preview mode rendering the Markdown like the chat does. Read-only content
 * opens in preview.
 */
export const MarkdownEditor: React.FC<MarkdownEditorProps> = ({
  value,
  onChange,
  readOnly,
  placeholder,
  ariaLabel,
  height = "16rem",
  defaultMode,
  className,
}) => {
  const [mode, setMode] = useState<EditorMode>(defaultMode ?? (readOnly ? "preview" : "edit"));
  const [view, setView] = useState<EditorView | null>(null);

  const format = useCallback(
    (action: FormatAction) => {
      if (!view) return;
      const commands: Record<FormatAction, () => boolean> = {
        bold: () => wrapSelection(view, "**", "**", "bold text"),
        italic: () => wrapSelection(view, "*", "*", "italic text"),
        heading: () => toggleLinePrefix(view, "## "),
        bullet: () => toggleLinePrefix(view, "- "),
        numbered: () => toggleLinePrefix(view, "1. "),
        quote: () => toggleLinePrefix(view, "> "),
        code: () => insertCodeBlock(view),
        link: () => insertLink(view),
      };
      commands[action]();
    },
    [view],
  );

  const changeMode = (next: EditorMode) => {
    setMode(next);
    // [Remount] The editor unmounts in preview mode; drop the stale view reference
    if (next === "preview") setView(null);
  };

  return (
    <div className={cn("overflow-hidden rounded-md border border-zinc-200 bg-white", className)}>
      <EditorToolbar
        mode={mode}
        onModeChange={changeMode}
        onFormat={format}
        canFormat={mode === "edit" && view !== null && !readOnly}
        readOnly={readOnly}
      />
      <div style={{ height }}>
        {mode === "edit" ? (
          <CodeMirrorPane
            value={value}
            onChange={onChange}
            readOnly={readOnly}
            placeholder={placeholder}
            ariaLabel={ariaLabel}
            onView={setView}
          />
        ) : (
          <div className="h-full overflow-y-auto px-5 py-4">
            {value.trim() ? (
              <MarkdownRenderer content={value} />
            ) : (
              <p className="text-xs text-zinc-400">Nothing to preview yet.</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
