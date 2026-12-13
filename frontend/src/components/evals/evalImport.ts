/**
 * Parses CSV or JSONL files into evaluation cases.
 *
 * Both formats use the same fields: `input` (required), `expected_output`, `tags`, and the
 * case checks (`must_contain`, `must_not_contain`, `expected_tools`, `forbidden_tools`,
 * `expected_subagents`, `max_steps`). In CSV, list fields separate items with `|`.
 */

import type { EvalCaseInput } from "@/types/eval";

const LIST_FIELDS = [
  "must_contain",
  "must_not_contain",
  "expected_tools",
  "forbidden_tools",
  "expected_subagents",
] as const;

export interface ImportResult {
  cases: EvalCaseInput[];
  errors: string[];
}

/** Splits CSV text into rows, honoring quoted fields with commas, quotes and newlines. */
function csvRows(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    if (quoted) {
      if (char === '"' && text[i + 1] === '"') {
        field += '"';
        i += 1;
      } else if (char === '"') quoted = false;
      else field += char;
    } else if (char === '"') quoted = true;
    else if (char === ",") {
      row.push(field);
      field = "";
    } else if (char === "\n" || char === "\r") {
      if (char === "\r" && text[i + 1] === "\n") i += 1;
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else field += char;
  }
  if (field !== "" || row.length > 0) rows.push([...row, field]);
  return rows.filter((r) => r.some((cell) => cell.trim() !== ""));
}

const asList = (value: unknown): string[] => {
  if (Array.isArray(value)) return value.map(String).map((v) => v.trim()).filter(Boolean);
  if (typeof value === "string") return value.split("|").map((v) => v.trim()).filter(Boolean);
  return [];
};

/** Builds a case from a record of fields; null when it has no input. */
function toCase(record: Record<string, unknown>): EvalCaseInput | null {
  const input = typeof record.input === "string" ? record.input.trim() : "";
  if (!input) return null;
  const checks: Record<string, unknown> = {};
  for (const field of LIST_FIELDS) checks[field] = asList(record[field]);
  const maxSteps = Number(record.max_steps);
  checks.max_steps = Number.isInteger(maxSteps) && maxSteps > 0 ? maxSteps : null;
  const expected = typeof record.expected_output === "string" ? record.expected_output.trim() : "";
  return {
    input,
    expected_output: expected || null,
    tags: asList(record.tags),
    checks,
    source: "import",
  };
}

function parseCsv(text: string): ImportResult {
  const [header, ...rows] = csvRows(text);
  if (!header) return { cases: [], errors: ["The file is empty."] };
  const columns = header.map((name) => name.trim().toLowerCase());
  if (!columns.includes("input")) return { cases: [], errors: ['The CSV needs an "input" column.'] };
  const cases: EvalCaseInput[] = [];
  const errors: string[] = [];
  rows.forEach((row, index) => {
    const record = Object.fromEntries(columns.map((name, i) => [name, row[i] ?? ""]));
    const parsed = toCase(record);
    if (parsed) cases.push(parsed);
    else errors.push(`Row ${index + 2}: empty input, skipped.`);
  });
  return { cases, errors };
}

function parseJsonl(text: string): ImportResult {
  const cases: EvalCaseInput[] = [];
  const errors: string[] = [];
  text.split(/\r?\n/).forEach((line, index) => {
    if (!line.trim()) return;
    try {
      const parsed = toCase(JSON.parse(line));
      if (parsed) cases.push(parsed);
      else errors.push(`Line ${index + 1}: no "input", skipped.`);
    } catch {
      errors.push(`Line ${index + 1}: invalid JSON, skipped.`);
    }
  });
  return { cases, errors };
}

/** Parses an uploaded file by its extension (.csv, else JSON Lines). */
export function parseCasesFile(fileName: string, text: string): ImportResult {
  return fileName.toLowerCase().endsWith(".csv") ? parseCsv(text) : parseJsonl(text);
}
