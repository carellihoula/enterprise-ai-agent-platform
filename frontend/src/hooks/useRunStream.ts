/**
 * Follows the durable run of a chat turn: streams it into the last assistant message, stops
 * it on the server, reattaches to it after a reload, and resumes after a dropped connection.
 */

import { useRef } from "react";
import type { Dispatch, SetStateAction } from "react";
import {
  cancelRun,
  resumeRunStream,
  streamChatCompletion,
  type RunStreamHandlers,
  type StreamChatParams,
} from "@/lib/api";
import { applyToolEvent, finishReasoning } from "@/lib/traceSteps";
import { toast } from "@/components/ui/toast";
import type { Message, PendingApproval } from "@/types/chat";

type TurnParams = Omit<StreamChatParams, keyof RunStreamHandlers | "abortSignal">;

interface UseRunStreamOptions {
  setMessages: Dispatch<SetStateAction<Message[]>>;
  setPendingApproval: (approval: PendingApproval | null) => void;
  setIsStreaming: (streaming: boolean) => void;
  /** Called once a turn is over (finished, stopped or failed). */
  onTurnEnded: () => void;
  /** Sends the last user message again. */
  onRetry: () => void;
}

/**
 * Applies a change to the last message when it is the assistant's.
 *
 * @param update - Change to apply.
 * @returns A state updater.
 */
function updateLastAssistant(update: (message: Message) => Message) {
  return (prev: Message[]): Message[] => {
    const lastIndex = prev.length - 1;
    if (lastIndex < 0 || prev[lastIndex].role !== "assistant") return prev;
    const next = [...prev];
    next[lastIndex] = update(next[lastIndex]);
    return next;
  };
}

/**
 * Streams chat turns as durable runs.
 *
 * @returns Actions to send, reattach and stop, and whether a stream is open.
 */
export function useRunStream({
  setMessages,
  setPendingApproval,
  setIsStreaming,
  onTurnEnded,
  onRetry,
}: UseRunStreamOptions) {
  const abortRef = useRef<AbortController | null>(null);
  const runIdRef = useRef<string | null>(null);
  const lastSeqRef = useRef(0);
  const resumedAfterDropRef = useRef(false);
  const replayingRef = useRef(false);
  // [Stale Streams] Events of a stream that was stopped or detached are ignored
  const generationRef = useRef(0);

  const end = () => {
    setMessages(updateLastAssistant((m) => ({ ...m, toolCalls: finishReasoning(m.toolCalls ?? []) })));
    setPendingApproval(null);
    setIsStreaming(false);
    abortRef.current = null;
    runIdRef.current = null;
    onTurnEnded();
  };

  const handlers = (): RunStreamHandlers => {
    const generation = generationRef.current;
    const live = () => generation === generationRef.current;
    const guarded = buildHandlers();
    return Object.fromEntries(
      Object.entries(guarded).map(([name, fn]) => [
        name,
        (...args: unknown[]) => {
          if (live()) (fn as (...a: unknown[]) => void)(...args);
        },
      ]),
    ) as unknown as RunStreamHandlers;
  };

  const buildHandlers = (): RunStreamHandlers => ({
    onRun: (runId) => {
      runIdRef.current = runId;
    },
    onSeq: (seq) => {
      lastSeqRef.current = Math.max(lastSeqRef.current, seq);
    },
    onTurnStart: (userMessage) => {
      // [Reattach] The question of a running turn is only saved when the run ends
      if (!replayingRef.current || !userMessage) return;
      setMessages((prev) => {
        const lastIndex = prev.length - 1;
        if (lastIndex < 0 || prev[lastIndex].role !== "assistant") return prev;
        return [...prev.slice(0, lastIndex), { role: "user", content: userMessage }, prev[lastIndex]];
      });
    },
    onChunk: (delta) => {
      setMessages(
        updateLastAssistant((m) => ({
          ...m,
          content: m.content + delta,
          toolCalls: m.toolCalls ? finishReasoning(m.toolCalls) : m.toolCalls,
        })),
      );
    },
    onToolEvent: (evt) => {
      if (evt.type === "approval_required" && evt.approval_id && evt.tool_name) {
        setPendingApproval({
          approvalId: evt.approval_id,
          toolName: evt.tool_name,
          arguments: evt.arguments,
          reason: evt.reason,
        });
        return;
      }
      // [HITL] A finished call (nested ones included) resolves any pending approval
      if (evt.type === "tool_end" || evt.event?.type === "tool_end") {
        setPendingApproval(null);
      }
      setMessages(
        updateLastAssistant((m) => ({ ...m, toolCalls: applyToolEvent(m.toolCalls ?? [], evt) })),
      );
    },
    onFinish: end,
    onError: (err) => {
      const aborted = err.name === "AbortError" || err.message.includes("aborted");
      const runId = runIdRef.current;
      if (!aborted && runId && !resumedAfterDropRef.current && err instanceof TypeError) {
        // [Resilience] The run goes on server-side: pick it up after the last event received
        resumedAfterDropRef.current = true;
        void follow(runId, lastSeqRef.current);
        return;
      }
      if (!aborted) {
        // [Partial Results] Same note as the saved answer, so a cut-off reply never looks complete
        setMessages(
          updateLastAssistant((m) =>
            m.content ? { ...m, content: `${m.content}\n\n_(Stopped by an error.)_` } : m,
          ),
        );
      }
      end();
      if (!aborted) {
        toast.add({
          variant: "destructive",
          title: "Generation Error",
          description: err.message || "Failed to generate AI response from backend.",
          actionProps: { children: "Retry", onClick: onRetry },
        });
      }
    },
  });

  const begin = (): AbortController => {
    generationRef.current += 1;
    const controller = new AbortController();
    abortRef.current = controller;
    lastSeqRef.current = 0;
    resumedAfterDropRef.current = false;
    return controller;
  };

  const follow = async (runId: string, after: number) => {
    const controller = new AbortController();
    abortRef.current = controller;
    runIdRef.current = runId;
    await resumeRunStream({ runId, after, abortSignal: controller.signal, ...handlers() });
  };

  /** Starts a new turn; the last message must be the empty assistant reply. */
  const send = async (params: TurnParams) => {
    replayingRef.current = false;
    const controller = begin();
    await streamChatCompletion({ ...params, abortSignal: controller.signal, ...handlers() });
  };

  /** Shows a turn still running in a reopened conversation, replaying it from the start. */
  const reattach = async (runId: string) => {
    replayingRef.current = true;
    setMessages((prev) => [...prev, { role: "assistant", content: "" }]);
    setIsStreaming(true);
    begin();
    await follow(runId, 0);
  };

  /** Stops the turn on the server, then closes the stream. */
  const stop = () => {
    const runId = runIdRef.current;
    if (runId) {
      cancelRun(runId).catch((err: Error) =>
        toast.error(err.message || "Could not stop the run.", "Stop Error"),
      );
    }
    generationRef.current += 1;
    abortRef.current?.abort();
    end();
  };

  /**
   * Stops following the turn without stopping it, e.g. when the user opens another
   * conversation; reopening this one reattaches to the run.
   */
  const detach = () => {
    generationRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    runIdRef.current = null;
    setPendingApproval(null);
    setIsStreaming(false);
  };

  return { send, reattach, stop, detach, isActive: () => abortRef.current !== null };
}
