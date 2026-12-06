"use client";

import React from "react";
import { Loader2 } from "lucide-react";
import { DELEGATE_TOOL, TASK_LIST_TOOL } from "@/lib/traceSteps";
import type { ToolExecutionBadge } from "@/types/chat";
import { splitToolName } from "./traceFormat";

interface RunStatusLineProps {
  steps?: ToolExecutionBadge[];
  hasAnswerText: boolean;
}

const REVIEW_TOOL = "review_answer";

/**
 * Describes what the agent is doing right now.
 *
 * @param steps - Trace steps of the answer.
 * @param hasAnswerText - Whether the answer text has started.
 * @returns A short sentence, or null while the answer text is being written.
 */
function currentActivity(steps: ToolExecutionBadge[], hasAnswerText: boolean): string | null {
  const active = steps.findLast(
    (step) => step.status === "running" || step.status === "preparing",
  );
  // [Between Steps] The model is choosing its next step or writing an answer held for review
  if (!active) return hasAnswerText ? null : steps.length ? "Working on it…" : "Starting…";
  if (active.type === "think") return "Thinking…";
  if (active.name === TASK_LIST_TOOL) return "Updating the plan…";
  if (active.name === REVIEW_TOOL) return "Checking the answer…";
  if (active.name === DELEGATE_TOOL) {
    const subagent = String(active.arguments?.subagent ?? "a sub-agent");
    return `Delegating to ${subagent}…`;
  }
  const { fn } = splitToolName(active.name);
  return active.status === "preparing" ? `Preparing ${fn}…` : `Running ${fn}…`;
}

/** One live line telling the user what the agent is doing while it works. */
export const RunStatusLine: React.FC<RunStatusLineProps> = ({ steps, hasAnswerText }) => {
  const activity = currentActivity(steps ?? [], hasAnswerText);
  if (!activity) return null;
  return (
    <div className="flex items-center gap-2 py-1 text-xs text-zinc-500" role="status" aria-live="polite">
      <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" />
      <span>{activity}</span>
    </div>
  );
};
