import React from "react";
import { CircleCheck, CircleX } from "lucide-react";
import type { EvalScore } from "@/types/eval";

const KIND_LABELS = { output: "Answer", trajectory: "Trajectory", judge: "Judge", case: "Case check" } as const;

/**
 * The verdict of each criterion on one attempt, with the reason it passed or failed.
 */
export const ScoreList: React.FC<{ scores: EvalScore[] }> = ({ scores }) => {
  if (scores.length === 0) return <p className="text-xs text-zinc-500">No criterion scored this attempt.</p>;
  // [Triage] Failures first: they are what the reader is looking for
  const ordered = [...scores].sort((a, b) => Number(a.passed) - Number(b.passed));
  return (
    <ul className="divide-y divide-zinc-100 rounded-lg border border-zinc-200">
      {ordered.map((score) => (
        <li key={score.criterion_id} className="flex items-start gap-2 px-3 py-2">
          {score.passed ? (
            <CircleCheck className="mt-px w-3.5 h-3.5 shrink-0 text-emerald-600" />
          ) : (
            <CircleX className="mt-px w-3.5 h-3.5 shrink-0 text-rose-600" />
          )}
          <div className="min-w-0">
            <div className="text-xs font-medium text-zinc-900">
              {score.name} <span className="font-normal text-zinc-400">· {KIND_LABELS[score.kind]}</span>
            </div>
            {score.reason && <p className="text-xs text-zinc-600">{score.reason}</p>}
          </div>
        </li>
      ))}
    </ul>
  );
};
