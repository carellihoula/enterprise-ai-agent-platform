"use client";

import React from "react";
import { Check, ChevronRight, GitFork, Loader2, Wrench, X } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ToolExecutionBadge } from "@/types/chat";
import { formatDuration, splitToolName } from "./traceFormat";

interface SubagentTraceStepProps {
  step: ToolExecutionBadge;
  isLast: boolean;
  isOpen: boolean;
  onToggle: () => void;
}

/**
 * Status icon of a step.
 *
 * @param status - Step status.
 * @returns The matching icon.
 */
function StatusIcon({ status }: { status: ToolExecutionBadge["status"] }) {
  if (status === "running" || status === "preparing") return <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" />;
  if (status === "error") return <X className="h-3.5 w-3.5 text-red-600" />;
  return <Check className="h-3.5 w-3.5 text-emerald-600" />;
}

/** One tool call made by the sub-agent, as a compact row. */
function NestedToolRow({ step }: { step: ToolExecutionBadge }) {
  const { server, fn } = splitToolName(step.name);
  return (
    <li className="flex items-center gap-2 py-1">
      <Wrench className="h-3 w-3 shrink-0 text-zinc-400" />
      <span className="shrink-0 rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[10px] text-zinc-600">
        {server}
      </span>
      <span className="truncate font-mono text-xs text-zinc-800">{fn}</span>
      <span className="ml-auto flex shrink-0 items-center gap-2">
        <StatusIcon status={step.status} />
        {step.status !== "running" && step.latencyMs !== undefined && (
          <span className="font-mono text-[11px] tabular-nums text-zinc-400">
            {formatDuration(step.latencyMs)}
          </span>
        )}
      </span>
    </li>
  );
}

/**
 * A delegation to a sub-agent in the agent trace: the sub-agent, its task, the tools it called
 * and the result it returned. Open while it runs so the user can follow its progress.
 */
export const SubagentTraceStep: React.FC<SubagentTraceStepProps> = ({
  step,
  isLast,
  isOpen,
  onToggle,
}) => {
  const isRunning = step.status === "running" || step.status === "preparing";
  const isError = step.status === "error";
  const expanded = isOpen || isRunning;
  const subagent = String(step.arguments?.subagent ?? "Sub-agent");
  const task = String(step.arguments?.task ?? "");
  const children = (step.children ?? []).filter((child) => child.type === "tool");
  const thinking = (step.children ?? []).findLast((child) => child.type === "think")?.text;
  // [Live Sub-agent] Only the end of a long text is shown while it is being written
  const liveText = step.liveText ? step.liveText.slice(-600) : "";

  return (
    <div className="relative grid grid-cols-[24px_minmax(0,1fr)] gap-3 pb-3">
      {!isLast && <span className="absolute bottom-0 left-[11.5px] top-6 w-px bg-zinc-200" />}
      <span
        className={cn(
          "relative z-10 grid h-6 w-6 place-items-center rounded-full border bg-white",
          isRunning && "border-blue-600 text-blue-600 ring-3 ring-blue-500/20",
          isError && "border-transparent bg-red-50 text-red-600",
          !isRunning && !isError && "border-zinc-200 text-zinc-800",
        )}
      >
        <GitFork className="h-3 w-3" />
      </span>

      <div className="min-w-0 overflow-hidden rounded-lg border border-zinc-200 bg-white shadow-2xs">
        <button
          type="button"
          disabled={isRunning}
          onClick={onToggle}
          aria-expanded={expanded}
          className="flex min-h-9 w-full items-center gap-2 px-2.5 py-1.5 text-left transition-colors hover:bg-zinc-50 disabled:cursor-default"
        >
          <ChevronRight
            className={cn(
              "h-3 w-3 shrink-0 text-zinc-400 transition-transform duration-150",
              expanded && "rotate-90",
            )}
          />
          <span className="shrink-0 rounded bg-zinc-100 px-1.5 py-0.5 text-[11px] font-medium text-zinc-600">
            Sub-agent
          </span>
          <span className="truncate text-[13px] font-medium text-zinc-900">{subagent}</span>
          {!expanded && task && (
            <span className="hidden flex-1 truncate text-xs text-zinc-400 sm:inline">{task}</span>
          )}
          <span className="ml-auto flex shrink-0 items-center gap-2">
            {children.length > 0 && (
              <span className="font-mono text-[11px] text-zinc-400">
                {children.length} tool{children.length === 1 ? "" : "s"}
              </span>
            )}
            <StatusIcon status={step.status} />
            {!isRunning && step.latencyMs !== undefined && (
              <span className="font-mono text-xs tabular-nums text-zinc-400">
                {formatDuration(step.latencyMs)}
              </span>
            )}
          </span>
        </button>

        {expanded && (
          <div className="space-y-2.5 border-t border-zinc-200 bg-zinc-50/40 px-3 py-2.5">
            {task && (
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                  Task
                </p>
                <p className="mt-0.5 whitespace-pre-wrap text-xs text-zinc-700">{task}</p>
              </div>
            )}
            {children.length > 0 && (
              <ul className="divide-y divide-zinc-100 rounded-md border border-zinc-200 bg-white px-2">
                {children.map((child, index) => (
                  <NestedToolRow key={child.id ?? `${child.name}-${index}`} step={child} />
                ))}
              </ul>
            )}
            {isRunning && thinking && !liveText && (
              <p className="line-clamp-3 border-l-2 border-zinc-200 pl-2 text-xs italic text-zinc-500">
                {thinking.slice(-300)}
              </p>
            )}
            {isRunning && liveText && (
              <p className="max-h-32 overflow-hidden whitespace-pre-wrap text-xs text-zinc-600">
                {liveText}
                <span className="ml-0.5 inline-block h-3 w-1 animate-pulse bg-zinc-400 align-middle" />
              </p>
            )}
            {isRunning && children.length === 0 && !thinking && !liveText && (
              <p className="text-xs text-zinc-500">Working on the task...</p>
            )}
            {!isRunning && step.output && (
              <div>
                <p
                  className={cn(
                    "text-[10px] font-semibold uppercase tracking-wider",
                    isError ? "text-red-600" : "text-zinc-500",
                  )}
                >
                  {isError ? "Error" : "Result"}
                </p>
                <p className="mt-0.5 max-h-60 overflow-y-auto whitespace-pre-wrap text-xs text-zinc-700">
                  {step.output}
                </p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
