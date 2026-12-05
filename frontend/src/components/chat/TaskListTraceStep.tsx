"use client";

import React from "react";
import { CheckCircle2, Circle, ListChecks, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ToolExecutionBadge } from "@/types/chat";

interface TaskListTraceStepProps {
  step: ToolExecutionBadge;
  isLast: boolean;
  /** Whether the answer is still being generated; a finished answer shows no spinner. */
  isActive: boolean;
}

interface PlannedTask {
  title: string;
  status: "pending" | "in_progress" | "done";
}

/**
 * Reads the plan from a task list tool call.
 *
 * @param step - The `update_task_list` step.
 * @returns The tasks, empty when the arguments are malformed.
 */
function tasksOf(step: ToolExecutionBadge): PlannedTask[] {
  const raw = step.arguments?.tasks;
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

/** The agent's current plan, shown as a checklist in the trace. */
export const TaskListTraceStep: React.FC<TaskListTraceStepProps> = ({ step, isLast, isActive }) => {
  const tasks = tasksOf(step);
  if (tasks.length === 0) return null;
  const done = tasks.filter((task) => task.status === "done").length;

  return (
    <div className="relative grid grid-cols-[24px_minmax(0,1fr)] gap-3 pb-3">
      {!isLast && <span className="absolute bottom-0 left-[11.5px] top-6 w-px bg-zinc-200" />}
      <span className="relative z-10 grid h-6 w-6 place-items-center rounded-full border border-zinc-200 bg-white text-zinc-800">
        <ListChecks className="h-3 w-3" />
      </span>
      <div className="min-w-0 rounded-lg border border-zinc-200 bg-white px-3 py-2 shadow-2xs">
        <div className="mb-1.5 flex items-center justify-between">
          <span className="text-[13px] font-medium text-zinc-900">Plan</span>
          <span className="font-mono text-[11px] text-zinc-400">
            {done}/{tasks.length} done
          </span>
        </div>
        <ul className="space-y-1">
          {tasks.map((task, index) => (
            <li key={`${task.title}-${index}`} className="flex items-center gap-2 text-xs">
              {task.status === "done" ? (
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
              ) : task.status === "in_progress" && isActive ? (
                <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-blue-600" />
              ) : (
                <Circle className="h-3.5 w-3.5 shrink-0 text-zinc-300" />
              )}
              <span
                className={cn(
                  "truncate",
                  task.status === "done" ? "text-zinc-400 line-through" : "text-zinc-700",
                  task.status === "in_progress" && isActive && "font-medium text-zinc-900",
                )}
              >
                {task.title}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
};
