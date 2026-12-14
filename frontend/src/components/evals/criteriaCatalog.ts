/**
 * Catalog of evaluation criteria: how each type is labelled, grouped and configured.
 */

import type { CriterionType, EvalCriterion } from "@/types/eval";

export type CriterionFamily = "output" | "trajectory" | "judge";
export type CriterionValueKind = "text" | "number" | "none";

export interface CriterionSpec {
  type: CriterionType;
  family: CriterionFamily;
  label: string;
  description: string;
  valueKind: CriterionValueKind;
  /** Label of the value field, saying what to type. */
  valueLabel?: string;
  placeholder?: string;
}

export const CRITERIA: CriterionSpec[] = [
  {
    type: "contains",
    family: "output",
    label: "Contains text",
    description: "The answer contains this text (case-insensitive).",
    valueKind: "text",
    valueLabel: "Text to find",
    placeholder: "e.g. Sources:",
  },
  {
    type: "not_contains",
    family: "output",
    label: "Does not contain text",
    description: "The answer never contains this text.",
    valueKind: "text",
    valueLabel: "Forbidden text",
    placeholder: "e.g. As an AI model",
  },
  {
    type: "regex",
    family: "output",
    label: "Matches a pattern",
    description: "The answer matches this regular expression.",
    valueKind: "text",
    valueLabel: "Regular expression",
    placeholder: "e.g. \\d{4}-\\d{2}-\\d{2}",
  },
  {
    type: "json_valid",
    family: "output",
    label: "Valid JSON",
    description: "The answer is valid JSON.",
    valueKind: "none",
  },
  {
    type: "min_urls",
    family: "output",
    label: "Cites sources",
    description: "The answer contains at least this many links.",
    valueKind: "number",
    valueLabel: "Minimum links",
    placeholder: "1",
  },
  {
    type: "max_length",
    family: "output",
    label: "Maximum length",
    description: "The answer has at most this many characters.",
    valueKind: "number",
    valueLabel: "Maximum characters",
    placeholder: "2000",
  },
  {
    type: "max_steps",
    family: "trajectory",
    label: "Maximum steps",
    description: "The agent calls at most this many tools (sub-agent work excluded).",
    valueKind: "number",
    valueLabel: "Maximum tool calls",
    placeholder: "5",
  },
  {
    type: "no_failed_tools",
    family: "trajectory",
    label: "No failed tool",
    description: "No tool call fails, including inside sub-agents.",
    valueKind: "none",
  },
  {
    type: "max_cost_usd",
    family: "trajectory",
    label: "Maximum cost",
    description: "One answer costs at most this many USD (needs model prices).",
    valueKind: "number",
    valueLabel: "Maximum USD",
    placeholder: "0.05",
  },
  {
    type: "max_latency_seconds",
    family: "trajectory",
    label: "Maximum duration",
    description: "One answer takes at most this many seconds.",
    valueKind: "number",
    valueLabel: "Maximum seconds",
    placeholder: "30",
  },
  {
    type: "judge_rubric",
    family: "judge",
    label: "Rubric",
    description: "The judge answers your yes/no question about each answer. Write it so that yes means pass.",
    valueKind: "text",
    valueLabel: "Question for the judge",
    placeholder: "e.g. Does the answer cite at least one official source?",
  },
  {
    type: "judge_reference",
    family: "judge",
    label: "Matches the expected answer",
    description: "The judge checks the answer agrees with the case's expected answer.",
    valueKind: "none",
  },
  {
    type: "judge_groundedness",
    family: "judge",
    label: "Grounded in knowledge",
    description: "The judge checks every claim is supported by the retrieved passages.",
    valueKind: "none",
  },
];

export const FAMILY_LABELS: Record<CriterionFamily, string> = {
  output: "Answer",
  trajectory: "Trajectory",
  judge: "LLM judge",
};

const BY_TYPE = new Map(CRITERIA.map((spec) => [spec.type, spec]));

/** Returns the spec of a criterion type. */
export const criterionSpec = (type: CriterionType): CriterionSpec =>
  BY_TYPE.get(type) ?? CRITERIA[0];

/** Whether a dataset needs a judge model to run. */
export const needsJudge = (criteria: EvalCriterion[]): boolean =>
  criteria.some((criterion) => criterionSpec(criterion.type).family === "judge");

/** A new criterion of a type, with its default value. */
export function newCriterion(type: CriterionType): EvalCriterion {
  const spec = criterionSpec(type);
  const value = spec.valueKind === "number" ? Number(spec.placeholder ?? 1) : spec.valueKind === "text" ? "" : null;
  return { id: crypto.randomUUID(), type, name: spec.label, value };
}
