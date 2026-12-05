/**
 * Markdown formatting commands applied to a CodeMirror editor (toolbar buttons and shortcuts).
 */

import { EditorSelection } from "@codemirror/state";
import type { EditorView } from "@codemirror/view";

/**
 * Wraps each selection with markers, or inserts a placeholder between them when nothing is
 * selected (e.g. **bold**). Applying it again on an already wrapped selection removes the markers.
 *
 * Returns true so it can be used directly as a keymap command.
 */
export function wrapSelection(view: EditorView, before: string, after = before, placeholder = "text"): boolean {
  const { state } = view;
  const change = state.changeByRange((range) => {
    const selected = state.sliceDoc(range.from, range.to);
    const outerFrom = range.from - before.length;
    const outerTo = range.to + after.length;
    const isWrapped =
      outerFrom >= 0 &&
      state.sliceDoc(outerFrom, range.from) === before &&
      state.sliceDoc(range.to, outerTo) === after;
    if (isWrapped) {
      return {
        changes: [
          { from: outerFrom, to: range.from, insert: "" },
          { from: range.to, to: outerTo, insert: "" },
        ],
        range: EditorSelection.range(outerFrom, range.to - before.length),
      };
    }
    const text = selected || placeholder;
    return {
      changes: { from: range.from, to: range.to, insert: `${before}${text}${after}` },
      range: EditorSelection.range(range.from + before.length, range.from + before.length + text.length),
    };
  });
  view.dispatch(state.update(change, { scrollIntoView: true, userEvent: "input" }));
  view.focus();
  return true;
}

/**
 * Adds a prefix to every selected line (headings, lists, quotes), or removes it when all lines
 * already start with it.
 *
 * Returns true so it can be used directly as a keymap command.
 */
export function toggleLinePrefix(view: EditorView, prefix: string): boolean {
  const { state } = view;
  const lines = new Map<number, { from: number; text: string }>();
  for (const range of state.selection.ranges) {
    for (let pos = range.from; pos <= range.to; ) {
      const line = state.doc.lineAt(pos);
      lines.set(line.number, { from: line.from, text: line.text });
      pos = line.to + 1;
    }
  }
  const entries = [...lines.values()];
  const allPrefixed = entries.every((line) => line.text.startsWith(prefix));
  const changes = entries.map((line) =>
    allPrefixed
      ? { from: line.from, to: line.from + prefix.length, insert: "" }
      : { from: line.from, insert: prefix },
  );
  view.dispatch({ changes, userEvent: "input" });
  view.focus();
  return true;
}

/**
 * Turns the selection into a Markdown link and selects the URL placeholder.
 *
 * Returns true so it can be used directly as a keymap command.
 */
export function insertLink(view: EditorView): boolean {
  const { state } = view;
  const range = state.selection.main;
  const label = state.sliceDoc(range.from, range.to) || "link text";
  const url = "https://";
  const insert = `[${label}](${url})`;
  const urlStart = range.from + label.length + 3;
  view.dispatch({
    changes: { from: range.from, to: range.to, insert },
    selection: EditorSelection.range(urlStart, urlStart + url.length),
    scrollIntoView: true,
    userEvent: "input",
  });
  view.focus();
  return true;
}

/**
 * Inserts a fenced code block around the selection.
 *
 * Returns true so it can be used directly as a keymap command.
 */
export function insertCodeBlock(view: EditorView): boolean {
  const { state } = view;
  const range = state.selection.main;
  const body = state.sliceDoc(range.from, range.to) || "code";
  const insert = `\`\`\`\n${body}\n\`\`\``;
  view.dispatch({
    changes: { from: range.from, to: range.to, insert },
    selection: EditorSelection.range(range.from + 4, range.from + 4 + body.length),
    scrollIntoView: true,
    userEvent: "input",
  });
  view.focus();
  return true;
}
