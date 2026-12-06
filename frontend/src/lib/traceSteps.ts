/**
 * Builds the agent trace (reasoning and tool steps) of a streaming assistant message from the
 * tool events of the chat stream. Sub-agent events are nested under their delegation step.
 */

import type { ChatToolEvent } from "@/lib/api";
import { parsePartialJson } from "@/lib/partialJson";
import type { ToolExecutionBadge } from "@/types/chat";

/** Tool name of a delegation to a sub-agent. */
export const DELEGATE_TOOL = "delegate_task";

/** Tool name of the agent's task list (plan). */
export const TASK_LIST_TOOL = "update_task_list";

/**
 * Marks running reasoning steps as done once the model moves on.
 *
 * @param steps - Current steps.
 * @returns Steps with no running reasoning left.
 */
export function finishReasoning(steps: ToolExecutionBadge[]): ToolExecutionBadge[] {
  return steps.map((step) =>
    step.type === "think" && step.status === "running" ? { ...step, status: "done" as const } : step,
  );
}

/**
 * Finds the running step a `tool_end` event closes.
 *
 * @param steps - Current steps.
 * @param evt - The `tool_end` event.
 * @returns Index of the step, or -1.
 */
function findRunningStep(steps: ToolExecutionBadge[], evt: ChatToolEvent): number {
  // [Parallel Calls] Two delegations share a tool name, so the call id wins when present
  if (evt.call_id) {
    const byId = steps.findLastIndex((step) => step.callId === evt.call_id);
    if (byId >= 0) return byId;
  }
  return steps.findLastIndex((step) => step.name === evt.tool_name && step.status === "running");
}

/**
 * Applies one stream event to a list of trace steps.
 *
 * @param steps - Current steps (not mutated).
 * @param evt - Tool event from the chat stream.
 * @returns The updated steps.
 */
export function applyToolEvent(
  steps: ToolExecutionBadge[],
  evt: ChatToolEvent,
): ToolExecutionBadge[] {
  if (evt.type === "subagent_event" && evt.event) {
    const parentIndex = steps.findLastIndex((step) => step.callId === evt.call_id);
    if (parentIndex < 0) return steps;
    const parent = steps[parentIndex];
    const next = [...steps];
    const inner = evt.event;
    next[parentIndex] =
      inner.type === "token"
        ? // [Live Sub-agent] Its answer is shown as it is written
          { ...parent, liveText: (parent.liveText ?? "") + (inner.delta_content ?? "") }
        : { ...parent, children: applyToolEvent(parent.children ?? [], inner) };
    return next;
  }
  if (evt.type === "tool_preparing" && evt.tool_name) {
    // [Live Tools] One step per call being written, updated as its arguments grow
    const id = `prep-${evt.round ?? 0}-${evt.index ?? 0}`;
    const prepared: ToolExecutionBadge = {
      id,
      type: "tool",
      name: evt.tool_name,
      status: "preparing",
      arguments: parsePartialJson(evt.args_text ?? ""),
      callId: evt.call_id ?? undefined,
    };
    const existing = steps.findIndex((step) => step.id === id);
    if (existing < 0) return [...finishReasoning(steps), prepared];
    const next = [...steps];
    next[existing] = { ...next[existing], ...prepared };
    return next;
  }
  if (evt.type === "think_delta" && evt.delta) {
    const last = steps[steps.length - 1];
    if (last && last.type === "think") {
      return [...steps.slice(0, -1), { ...last, text: (last.text ?? "") + evt.delta }];
    }
    return [
      ...steps,
      { id: `think-${steps.length}`, type: "think", name: "Reasoning", status: "running", text: evt.delta },
    ];
  }
  if (evt.type === "think" && evt.text) {
    return [
      ...steps,
      { id: `think-${steps.length}`, type: "think", name: "Reasoning", status: "done", text: evt.text },
    ];
  }
  if (evt.type === "tool_start" && evt.tool_name) {
    // [Live Tools] The call that was being written now runs, in the same place
    const preparing = steps.findIndex(
      (step) =>
        step.status === "preparing" &&
        ((evt.call_id && step.callId === evt.call_id) || step.name === evt.tool_name),
    );
    if (preparing >= 0) {
      const next = [...steps];
      next[preparing] = {
        ...next[preparing],
        status: "running",
        arguments: evt.arguments,
        callId: evt.call_id,
      };
      return next;
    }
    return [
      ...finishReasoning(steps),
      {
        id: `tool-${steps.length}`,
        type: "tool",
        name: evt.tool_name,
        status: "running",
        arguments: evt.arguments,
        callId: evt.call_id,
      },
    ];
  }
  if (evt.type === "tool_end" && evt.tool_name) {
    const index = findRunningStep(steps, evt);
    const previous = index >= 0 ? steps[index] : undefined;
    const resolved: ToolExecutionBadge = {
      ...previous,
      id: previous?.id ?? `tool-${steps.length}`,
      type: "tool",
      name: evt.tool_name,
      status: evt.ok === false ? "error" : "done",
      latencyMs: evt.latency_ms,
      output: evt.output,
      callId: evt.call_id ?? previous?.callId,
    };
    if (index < 0) return [...steps, resolved];
    const next = [...steps];
    next[index] = resolved;
    return next;
  }
  return steps;
}
