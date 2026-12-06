"use client";

import React from "react";
import { CheckCircle2, Circle, ListChecks, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { TASK_LIST_TOOL } from "@/lib/traceSteps";
import type { ToolExecutionBadge } from "@/types/chat";

interface LivePlanProps {
  steps?: ToolExecutionBadge[];
  /** Whether the agent is still working; a finished answer shows no spinner. */
  isActive: boolean;
}

interface PlannedTask {
  title: string;
  status: "pending" | "in_progress" | "done";
}

/**
 * Reads the latest version of the agent's plan, including one still being written.
 *
 * @param steps - Trace steps of the answer.
 * @returns The tasks in order, empty without a plan.
 */
function latestPlan(steps: ToolExecutionBadge[]): PlannedTask[] {
  const step = steps.findLast((item) => item.name === TASK_LIST_TOOL);
  const raw = step?.arguments?.tasks;
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((item): item is Record<string, unknown> => typeof item === "object" && item !== null)
    .map((item) => ({
      title: String(item.title ?? ""),
      status:
        item.status === "done" || item.status === "in_progress"
          ? (item.status as PlannedTask["status"])
          : "pending",
    }))
    .filter((task) => task.title);
}

/** Status mark of one task: spinner while it runs, check once validated. */
function TaskMark({ status, isActive }: { status: PlannedTask["status"]; isActive: boolean }) {
  if (status === "done") {
    return <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-label="Done" />;
  }
  if (status === "in_progress" && isActive) {
    return <Loader2 className="h-4 w-4 shrink-0 animate-spin text-blue-600" aria-label="In progress" />;
  }
  return <Circle className="h-4 w-4 shrink-0 text-zinc-300" aria-label="To do" />;
}

/**
 * The agent's plan, pinned above its answer and updated live: tasks appear as the agent writes
 * them, the current one spins, and each one gets a check when it is done.
 */
export const LivePlan: React.FC<LivePlanProps> = ({ steps, isActive }) => {
  const tasks = latestPlan(steps ?? []);
  if (tasks.length === 0) return null;
  const done = tasks.filter((task) => task.status === "done").length;

  return (
    <div className="mb-3 rounded-lg border border-zinc-200 bg-white px-3.5 py-3 shadow-2xs">
      <div className="mb-2 flex items-center justify-between">
        <span className="flex items-center gap-1.5 text-[13px] font-medium text-zinc-900">
          <ListChecks className="h-3.5 w-3.5 text-zinc-500" />
          Plan
        </span>
        <span className="font-mono text-[11px] tabular-nums text-zinc-400">
          {done}/{tasks.length}
        </span>
      </div>
      <ol className="space-y-1.5">
        {tasks.map((task, index) => (
          <li
            key={`${index}-${task.title}`}
            className="flex items-start gap-2.5 text-[13px] leading-5 transition-colors duration-300"
          >
            <span className="mt-0.5">
              <TaskMark status={task.status} isActive={isActive} />
            </span>
            <span
              className={cn(
                "min-w-0",
                task.status === "done" && "text-zinc-500",
                task.status === "in_progress" && isActive && "font-medium text-zinc-900",
                task.status === "pending" && "text-zinc-600",
              )}
            >
              {task.title}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
};
