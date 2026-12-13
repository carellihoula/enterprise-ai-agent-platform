import React from "react";
import { AlertTriangle, CircleCheck, FlaskConical } from "lucide-react";
import { cn } from "@/lib/utils";
import { useEvalAgentSummary, useEvalDatasets } from "@/hooks/useEvals";
import { formatRate } from "./evalFormat";

// [Signal] Below this pass rate an evaluated draft is a warning, not a green light
const LOW_PASS_RATE = 0.6;

interface PublishEvalReminderProps {
  agentId: string;
  /** Whether form edits are saved first: those are not covered by the draft's evaluation. */
  savesFormFirst?: boolean;
}

/**
 * Tells, before publishing, whether the draft was evaluated and whether it regresses.
 */
export const PublishEvalReminder: React.FC<PublishEvalReminderProps> = ({ agentId, savesFormFirst = false }) => {
  const datasets = useEvalDatasets(agentId);
  const summary = useEvalAgentSummary(agentId);
  if (!datasets.data || !summary.data || datasets.data.length === 0) return null;

  const draft = summary.data.draft;
  const live = summary.data.live;
  const regressions = summary.data.regressions ?? 0;

  let tone = "border-amber-200 bg-amber-50 text-amber-800";
  let Icon = FlaskConical;
  let text = "The draft has not been evaluated since its last change. Run a dataset in Evaluations first.";
  if (draft && regressions > 0) {
    tone = "border-rose-200 bg-rose-50 text-rose-800";
    Icon = AlertTriangle;
    text = `The draft fails ${regressions} case${regressions === 1 ? "" : "s"} the live version passes (pass rate ${formatRate(draft.summary.pass_rate)}, live ${formatRate(live?.summary.pass_rate)}).`;
  } else if (draft) {
    const dataset = datasets.data.find((item) => item.id === draft.dataset_id)?.name ?? "a deleted dataset";
    const low = (draft.summary.pass_rate ?? 0) < LOW_PASS_RATE;
    tone = low ? "border-amber-200 bg-amber-50 text-amber-800" : "border-emerald-200 bg-emerald-50 text-emerald-800";
    Icon = low ? AlertTriangle : CircleCheck;
    text = live
      ? `Evaluated on “${dataset}”: pass rate ${formatRate(draft.summary.pass_rate)}, live ${formatRate(live.summary.pass_rate)}, no regression.`
      : `Evaluated on “${dataset}”: pass rate ${formatRate(draft.summary.pass_rate)}. The live version has no run on this dataset to compare with.`;
  }
  return (
    <div className={cn("flex items-start gap-2 rounded-lg border px-3 py-2 text-xs", tone)}>
      <Icon className="mt-px w-3.5 h-3.5 shrink-0" />
      <span>
        {text}
        {draft && savesFormFirst && " Edits not saved yet are not covered."}
      </span>
    </div>
  );
};
