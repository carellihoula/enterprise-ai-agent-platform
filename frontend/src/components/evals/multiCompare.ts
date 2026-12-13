/**
 * Builds the case-by-run grid of a comparison between a reference run and several others.
 */

import type { EvalCaseChange, EvalComparison } from "@/types/eval";

export interface GridCell {
  rate: number | null;
  /** How the case moved against the reference; null for the reference itself. */
  change: EvalCaseChange | null;
  failures: string[];
}

export interface GridRow {
  caseId: string;
  input: string;
  /** Reference first, then one cell per compared run. */
  cells: GridCell[];
  /** Whether any compared run changed the outcome of this case. */
  changed: boolean;
}

const MOVES: ReadonlySet<EvalCaseChange> = new Set(["regression", "fixed", "new", "removed"]);

/** Turns pairwise comparisons (reference against each run) into one row per case, regressions first. */
export function comparisonGrid(comparisons: EvalComparison[]): GridRow[] {
  const rows = new Map<string, GridRow>();
  comparisons.forEach((comparison, index) => {
    for (const entry of comparison.cases) {
      let row = rows.get(entry.case_id);
      if (!row) {
        const empty: GridCell = { rate: null, change: "new", failures: [] };
        row = {
          caseId: entry.case_id,
          input: entry.input,
          cells: [
            { rate: entry.base_pass_rate, change: null, failures: entry.base_failures ?? [] },
            ...comparisons.map(() => ({ ...empty })),
          ],
          changed: false,
        };
        rows.set(entry.case_id, row);
      }
      row.cells[index + 1] = {
        rate: entry.target_pass_rate,
        change: entry.change,
        failures: entry.target_failures ?? [],
      };
      row.changed ||= MOVES.has(entry.change);
    }
  });
  const regressed = (row: GridRow) => row.cells.some((cell) => cell.change === "regression");
  return [...rows.values()].sort((a, b) => Number(regressed(b)) - Number(regressed(a)));
}
