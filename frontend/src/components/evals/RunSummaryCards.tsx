import React from "react";
import type { EvalRunDetail } from "@/types/eval";
import { StatTile } from "./StatTile";
import { formatCost, formatDuration, formatRate, rateTone } from "./evalFormat";

/**
 * Key figures of a finished run: success, first-try success, effort, speed and cost.
 */
export const RunSummaryCards: React.FC<{ run: EvalRunDetail }> = ({ run }) => {
  const s = run.summary;
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
      <StatTile
        label="Pass rate"
        value={formatRate(s.pass_rate)}
        valueClassName={rateTone(s.pass_rate)}
        hint={`${s.passed_cases ?? 0} of ${s.cases ?? 0} cases`}
      />
      <StatTile label="First try" value={formatRate(s.first_try_rate)} hint="Passed with no failed tool" />
      <StatTile label="Average steps" value={s.avg_steps !== undefined ? s.avg_steps.toFixed(1) : "–"} hint="Tool calls per answer" />
      <StatTile label="Median duration" value={formatDuration(s.latency_p50_ms)} hint={`${s.attempts ?? 0} attempts`} />
      <StatTile
        label="Cost"
        value={formatCost(s.cost_usd)}
        hint={s.judge_cost_usd ? `Judge ${formatCost(s.judge_cost_usd)}` : "Agent and sub-agents"}
      />
    </div>
  );
};
