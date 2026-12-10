/**
 * Pure helpers comparing two agent configurations: a line diff for long texts and a
 * field-by-field summary for everything else.
 */

import type { AgentVersionDetail } from "@/types/version";

export type DiffLineKind = "same" | "added" | "removed";

export interface DiffLine {
  kind: DiffLineKind;
  text: string;
}

/** A diff line, or a placeholder for a run of unchanged lines that is folded away. */
export type DiffRow = DiffLine | { kind: "skip"; count: number };

export interface FieldChange {
  label: string;
  before: string;
  after: string;
}

/** Above this size the line diff falls back to "all removed, all added" to stay fast. */
const MAX_DIFF_CELLS = 4_000_000;

/**
 * Computes a line diff with a longest-common-subsequence table.
 */
export function diffLines(before: string, after: string): DiffLine[] {
  const a = before.split("\n");
  const b = after.split("\n");
  if (a.length * b.length > MAX_DIFF_CELLS) {
    return [
      ...a.map((text) => ({ kind: "removed" as const, text })),
      ...b.map((text) => ({ kind: "added" as const, text })),
    ];
  }
  const lcs: number[][] = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const lines: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      lines.push({ kind: "same", text: a[i] });
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) {
      lines.push({ kind: "removed", text: a[i++] });
    } else {
      lines.push({ kind: "added", text: b[j++] });
    }
  }
  while (i < a.length) lines.push({ kind: "removed", text: a[i++] });
  while (j < b.length) lines.push({ kind: "added", text: b[j++] });
  return lines;
}

/**
 * Folds unchanged lines far from any change, keeping `context` lines around each change.
 */
export function foldUnchanged(lines: DiffLine[], context = 2): DiffRow[] {
  const keep = lines.map((line) => line.kind !== "same");
  lines.forEach((line, index) => {
    if (line.kind === "same") return;
    for (let k = Math.max(0, index - context); k <= Math.min(lines.length - 1, index + context); k++) {
      keep[k] = true;
    }
  });
  const rows: DiffRow[] = [];
  let skipped = 0;
  lines.forEach((line, index) => {
    if (keep[index]) {
      if (skipped) rows.push({ kind: "skip", count: skipped });
      skipped = 0;
      rows.push(line);
    } else {
      skipped++;
    }
  });
  if (skipped) rows.push({ kind: "skip", count: skipped });
  return rows;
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
