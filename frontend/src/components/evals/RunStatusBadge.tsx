import React from "react";
import { CircleCheck, CircleSlash, CircleX, Clock, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { EvalRunBrief } from "@/types/eval";
import { RUN_STATUS_LABELS } from "./evalFormat";

const ICONS = {
  queued: Clock,
  running: Loader2,
  completed: CircleCheck,
  failed: CircleX,
  cancelled: CircleSlash,
} as const;

const TONES = {
  queued: "bg-zinc-100 text-zinc-600",
  running: "bg-sky-50 text-sky-700",
  completed: "bg-emerald-50 text-emerald-700",
  failed: "bg-rose-50 text-rose-700",
  cancelled: "bg-amber-50 text-amber-700",
} as const;

interface RunStatusBadgeProps {
  run: Pick<EvalRunBrief, "status" | "done" | "total">;
}

/**
 * Shows the state of a run, with its progress while it runs.
 */
export const RunStatusBadge: React.FC<RunStatusBadgeProps> = ({ run }) => {
  const Icon = ICONS[run.status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap",
        TONES[run.status],
      )}
    >
      <Icon className={cn("w-3 h-3", run.status === "running" && "animate-spin")} />
      {RUN_STATUS_LABELS[run.status]}
      {run.status === "running" && ` ${run.done}/${run.total}`}
    </span>
  );
};
