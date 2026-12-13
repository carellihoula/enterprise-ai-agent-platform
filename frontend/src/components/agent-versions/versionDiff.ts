/**
 * Pure helpers comparing two agent configurations: a line diff for long texts and a
 * field-by-field summary for everything else.
 */

import type { AgentVersionDetail } from "@/types/version";

export type DiffLineKind = "same" | "added" | "removed";

export interface DiffLine {
  kind: DiffLineKind;
  text: string;
  /** Line number in the "from" text; absent on added lines. */
  oldNo?: number;
  /** Line number in the "to" text; absent on removed lines. */
  newNo?: number;
}

/** A diff line, or a run of unchanged lines folded away that the reader can expand. */
export type DiffRow = DiffLine | { kind: "skip"; lines: DiffLine[] };

export interface FieldChange {
  label: string;
  before: string;
  after: string;
}

/** Above this size the line diff falls back to "all removed, all added" to stay fast. */
const MAX_DIFF_CELLS = 4_000_000;

/**
 * Computes a numbered line diff with a longest-common-subsequence table.
 */
export function diffLines(before: string, after: string): DiffLine[] {
  const a = before.split("\n");
  const b = after.split("\n");
  const lines: DiffLine[] = [];
  let i = 0;
  let j = 0;
  const removed = () => lines.push({ kind: "removed", text: a[i], oldNo: ++i });
  const added = () => lines.push({ kind: "added", text: b[j], newNo: ++j });
  if (a.length * b.length > MAX_DIFF_CELLS) {
    while (i < a.length) removed();
    while (j < b.length) added();
    return lines;
  }
  const lcs: number[][] = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let x = a.length - 1; x >= 0; x--) {
    for (let y = b.length - 1; y >= 0; y--) {
      lcs[x][y] = a[x] === b[y] ? lcs[x + 1][y + 1] + 1 : Math.max(lcs[x + 1][y], lcs[x][y + 1]);
    }
  }
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      lines.push({ kind: "same", text: a[i], oldNo: ++i, newNo: ++j });
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) {
      removed();
    } else {
      added();
    }
  }
  while (i < a.length) removed();
  while (j < b.length) added();
  return lines;
}

/**
 * Folds unchanged lines far from any change, keeping `context` lines around each change.
 */
export function foldUnchanged(lines: DiffLine[], context = 3): DiffRow[] {
  const keep = lines.map((line) => line.kind !== "same");
  lines.forEach((line, index) => {
    if (line.kind === "same") return;
    for (let k = Math.max(0, index - context); k <= Math.min(lines.length - 1, index + context); k++) {
      keep[k] = true;
    }
  });
  const rows: DiffRow[] = [];
  let hidden: DiffLine[] = [];
  lines.forEach((line, index) => {
    if (keep[index]) {
      if (hidden.length) rows.push({ kind: "skip", lines: hidden });
      hidden = [];
      rows.push(line);
    } else {
      hidden.push(line);
    }
  });
  if (hidden.length) rows.push({ kind: "skip", lines: hidden });
  return rows;
}

/**
 * Counts added and removed lines, as shown in a diff header.
 */
export function diffStat(lines: DiffLine[]): { added: number; removed: number } {
  return {
    added: lines.filter((line) => line.kind === "added").length,
    removed: lines.filter((line) => line.kind === "removed").length,
  };
}

/**
 * Turns setting changes into diff lines: the old value removed, the new one added.
 */
export function settingLines(changes: FieldChange[]): Array<DiffLine & { label: string }> {
  return changes.flatMap((change) => [
    ...(change.before !== "—"
      ? [{ kind: "removed" as const, text: change.before, label: change.label }]
      : []),
    ...(change.after !== "—"
      ? [{ kind: "added" as const, text: change.after, label: change.label }]
      : []),
  ]);
}

const SCALAR_FIELDS: Array<[string, string]> = [
  ["name", "Name"],
  ["description", "Description"],
  ["provider_id", "Provider"],
  ["model_name", "Model"],
  ["temperature", "Temperature"],
  ["max_tokens", "Max output tokens"],
  ["enable_reasoning", "Reasoning"],
  ["reasoning_effort", "Reasoning effort"],
];

const JSON_FIELDS: Array<[string, string]> = [
  ["policies", "Policies"],
  ["run_limits", "Run limits"],
  ["subagent_settings", "Sub-agent settings"],
];

const display = (value: unknown): string => {
  if (value === null || value === undefined || value === "") return "none";
  if (typeof value === "boolean") return value ? "on" : "off";
  return String(value);
};

const named = (items: unknown): string[] =>
  Array.isArray(items)
    ? items.map((item) =>
        item && typeof item === "object" && "name" in item
          ? String((item as { name: unknown }).name)
          : JSON.stringify(item)
      )
    : [];

const stable = (value: unknown): string => JSON.stringify(value ?? null);

/**
 * Describes a change between two named lists: added and removed entries.
 */
function listChange(label: string, before: string[], after: string[]): FieldChange | null {
  const removed = before.filter((name) => !after.includes(name));
  const added = after.filter((name) => !before.includes(name));
  if (!removed.length && !added.length) return null;
  return {
    label,
    before: removed.length ? removed.join(", ") : "—",
    after: added.length ? added.join(", ") : "—",
  };
}

/**
 * Summarizes every difference between two configurations except the instructions, which
 * are shown as a line diff.
 */
export function configChanges(base: AgentVersionDetail, target: AgentVersionDetail): FieldChange[] {
  const changes: FieldChange[] = [];
  for (const [key, label] of SCALAR_FIELDS) {
    if (stable(base.config[key]) !== stable(target.config[key])) {
      changes.push({ label, before: display(base.config[key]), after: display(target.config[key]) });
    }
  }
  const toolChange = listChange("Tools", named(base.config.tools), named(target.config.tools));
  if (toolChange) changes.push(toolChange);
  else if (stable(base.config.tools) !== stable(target.config.tools)) {
    changes.push({ label: "Tools", before: "settings", after: "settings changed" });
  }
  const knowledgeChange = listChange(
    "Knowledge",
    named(base.config.knowledge),
    named(target.config.knowledge)
  );
  if (knowledgeChange) changes.push(knowledgeChange);

  const skillChange = listChange(
    "Skills",
    base.skills.map((s) => s.name),
    target.skills.map((s) => s.name)
  );
  if (skillChange) changes.push(skillChange);
  const editedSkills = target.skills.filter((skill) => {
    const previous = base.skills.find((s) => s.name === skill.name);
    return previous && previous.content_hash !== skill.content_hash;
  });
  if (editedSkills.length) {
    changes.push({
      label: "Skill content",
      before: "previous instructions or files",
      after: `edited: ${editedSkills.map((s) => s.name).join(", ")}`,
    });
  }

  const pin = (s: { name: string; number: number | null }) =>
    s.number != null ? `${s.name} v${s.number}` : `${s.name} (not published yet)`;
  const subChange = listChange("Sub-agents", base.subagents.map(pin), target.subagents.map(pin));
  if (subChange) changes.push(subChange);

  for (const [key, label] of JSON_FIELDS) {
    if (stable(base.config[key]) !== stable(target.config[key])) {
      changes.push({ label, before: stable(base.config[key]), after: stable(target.config[key]) });
    }
  }
  return changes;
}
