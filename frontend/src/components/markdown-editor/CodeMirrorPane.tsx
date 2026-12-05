"use client";

import React, { useMemo } from "react";
import CodeMirror from "@uiw/react-codemirror";
import {
  deleteMarkupBackward,
  insertNewlineContinueMarkup,
  markdown,
  markdownLanguage,
} from "@codemirror/lang-markdown";
import { languages } from "@codemirror/language-data";
import { Prec } from "@codemirror/state";
import { EditorView, keymap } from "@codemirror/view";
import { insertLink, wrapSelection } from "./formatting";

interface CodeMirrorPaneProps {
  value: string;
  onChange: (value: string) => void;
  readOnly?: boolean;
  placeholder?: string;
  ariaLabel?: string;
  onView: (view: EditorView) => void;
}

// [Look] Light theme matching the app's zinc palette and monospace inputs
const editorTheme = EditorView.theme({
  "&": { height: "100%", fontSize: "12px", backgroundColor: "#ffffff" },
  "&.cm-focused": { outline: "none" },
  ".cm-scroller": { fontFamily: "var(--font-geist-mono), ui-monospace, monospace", lineHeight: "1.6" },
  ".cm-content": { padding: "8px 0" },
  ".cm-gutters": { backgroundColor: "#fafafa", color: "#a1a1aa", borderRight: "1px solid #e4e4e7" },
  ".cm-activeLine": { backgroundColor: "#f4f4f580" },
  ".cm-activeLineGutter": { backgroundColor: "#f4f4f5", color: "#52525b" },
  ".cm-placeholder": { color: "#a1a1aa" },
});

/**
 * CodeMirror 6 editor configured for Markdown: syntax highlighting (including fenced code in
 * many languages), line numbers, folding, search (Ctrl+F), list continuation on Enter, and
 * formatting shortcuts (Ctrl+B, Ctrl+I, Ctrl+K).
 */
const CodeMirrorPane: React.FC<CodeMirrorPaneProps> = ({
  value,
  onChange,
  readOnly,
  placeholder,
  ariaLabel,
  onView,
}) => {
  const extensions = useMemo(
    () => [
      markdown({ base: markdownLanguage, codeLanguages: languages }),
      // [Lists] The default Enter key would win over Markdown's; continue lists and quotes first
      Prec.high(
        keymap.of([
          { key: "Enter", run: insertNewlineContinueMarkup },
          { key: "Backspace", run: deleteMarkupBackward },
        ]),
      ),
      EditorView.lineWrapping,
      EditorView.contentAttributes.of({ "aria-label": ariaLabel ?? "Markdown editor" }),
      // [Shortcuts] Ctrl+I is "select parent syntax" in the default keymap; formatting wins here
      Prec.high(
        keymap.of([
          { key: "Mod-b", run: (view) => wrapSelection(view, "**", "**", "bold text") },
          { key: "Mod-i", run: (view) => wrapSelection(view, "*", "*", "italic text") },
          { key: "Mod-k", run: insertLink },
        ]),
      ),
      editorTheme,
    ],
    [ariaLabel],
  );

  return (
    <CodeMirror
      value={value}
      onChange={onChange}
      readOnly={readOnly}
      editable={!readOnly}
      placeholder={placeholder}
      extensions={extensions}
      onCreateEditor={onView}
      height="100%"
      className="h-full"
      basicSetup={{
        lineNumbers: true,
        foldGutter: true,
        highlightActiveLine: true,
        highlightActiveLineGutter: true,
        bracketMatching: true,
        closeBrackets: false,
        autocompletion: false,
        searchKeymap: true,
        tabSize: 2,
      }}
    />
  );
};

export default CodeMirrorPane;
