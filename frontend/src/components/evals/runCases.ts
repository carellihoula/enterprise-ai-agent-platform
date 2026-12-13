/**
 * Groups the attempts of a run by case, mirroring the server's pass rule.
 */

import type { EvalFrozenCase, EvalResult, EvalRunDetail } from "@/types/eval";

// [Server Parity] Same threshold as the backend: a case passes when most attempts pass
const PASS_THRESHOLD = 0.5;

export interface CaseRow {
  item: EvalFrozenCase;
  attempts: EvalResult[];
  passRate: number | null;
  passed: boolean | null;
  avgSteps: number | null;
  costUsd: number | null;
  firstTry: boolean;
  hasError: boolean;
}

/** Builds one row per frozen case, in dataset order, with its attempts. */
export function caseRows(run: EvalRunDetail): CaseRow[] {
  const byCase = new Map<string, EvalResult[]>();
  for (const result of run.results) {
    const list = byCase.get(result.case_id) ?? [];
    list.push(result);
    byCase.set(result.case_id, list);
  }
  return run.cases.map((item) => {
    const attempts = (byCase.get(item.id) ?? []).sort((a, b) => a.attempt - b.attempt);
    if (attempts.length === 0) {
      return { item, attempts, passRate: null, passed: null, avgSteps: null, costUsd: null, firstTry: false, hasError: false };
    }
    const passRate = attempts.filter((a) => a.status === "passed").length / attempts.length;
    const costs = attempts.map((a) => a.metrics.agent_cost_usd).filter((c): c is number => typeof c === "number");
    return {
      item,
      attempts,
      passRate,
      passed: passRate >= PASS_THRESHOLD,
      avgSteps: attempts.reduce((sum, a) => sum + (a.metrics.steps ?? 0), 0) / attempts.length,
      costUsd: costs.length ? costs.reduce((sum, c) => sum + c, 0) : null,
      firstTry: attempts.every((a) => a.first_try),
      hasError: attempts.some((a) => a.status === "error"),
    };
  });
}
