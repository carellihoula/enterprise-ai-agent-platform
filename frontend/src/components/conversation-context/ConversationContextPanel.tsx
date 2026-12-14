import React, { useState } from "react";
import { AlertCircle, Layers, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import { useConversationContext } from "@/hooks/useConversationContext";
import type { ContextResetTarget } from "@/types/conversationContext";
import { ContextActions } from "./ContextActions";
import { ContextMessageCounts } from "./ContextMessageCounts";
import { ContextSectionRow } from "./ContextSectionRow";
import { ContextRoomRows } from "./ContextRoomRows";
import { ContextUsageBar } from "./ContextUsageBar";
import { formatTokens } from "./sectionStyles";

interface ConversationContextPanelProps {
  sessionId: string | null;
  /** A turn is running: resets are refused by the server until it ends. */
  isStreaming: boolean;
  onClose: () => void;
}

/**
 * Side panel showing what the conversation sends to its agent, how full that context is,
 * and controls to clear what it keeps between turns.
 */
export const ConversationContextPanel: React.FC<ConversationContextPanelProps> = ({ sessionId, isStreaming, onClose }) => {
  const { context, isLoading, reset, forget } = useConversationContext(sessionId);
  const [forgottenIds, setForgottenIds] = useState<Set<string>>(new Set());
  const confirm = useConfirmDialog();
  const snapshot = context?.snapshot ?? null;

  const handleReset = (target: ContextResetTarget) => {
    if (target !== "all") return reset.mutate(target);
    confirm.ask({
      title: "Start fresh?",
      description:
        "The messages stay on screen, but none of them, their summary or their tool results are sent to the agent again. This cannot be undone.",
      confirmLabel: "Start fresh",
      onConfirm: () => reset.mutateAsync("all"),
    });
  };

  const handleForget = (memoryId: string) =>
    forget.mutate(memoryId, { onSuccess: () => setForgottenIds((prev) => new Set(prev).add(memoryId)) });

  return (
    <aside className="flex h-full w-80 shrink-0 flex-col border-l border-zinc-200 bg-white" aria-label="Conversation context">
      <header className="flex items-center justify-between border-b border-zinc-100 px-4 py-2.5">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-zinc-900">
          <Layers className="h-4 w-4" /> Context
        </h3>
        <Button variant="ghost" size="icon" className="h-7 w-7" onClick={onClose} aria-label="Close context">
          <X className="h-4 w-4" />
        </Button>
      </header>
      <div className="flex-1 space-y-5 overflow-y-auto p-4">
        {!sessionId ? (
          <p className="text-xs text-zinc-500">Send a message to see what the agent receives.</p>
        ) : isLoading || !context ? (
          <p className="text-xs text-zinc-400">Loading the context…</p>
        ) : !snapshot ? (
          <p className="text-xs text-zinc-500">The context is recorded from the next message you send.</p>
        ) : (
          <>
            {snapshot.outdated && (
              <p className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-800">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                The conversation changed since this message. The figures update with the next one.
              </p>
            )}
            <ContextUsageBar snapshot={snapshot} />
            <div>
              <h4 className="mb-1 text-[11px] font-medium uppercase tracking-wider text-zinc-400">What the agent received</h4>
              {snapshot.sections.map((section) => (
                <ContextSectionRow
                  key={section.key}
                  section={section}
                  budget={snapshot.budget_tokens}
                  forgottenIds={forgottenIds}
                  onForgetMemory={handleForget}
                />
              ))}
              <ContextRoomRows snapshot={snapshot} />
            </div>
            <ContextMessageCounts counts={snapshot.messages} />
          </>
        )}
        {context && <ContextActions context={context} disabled={isStreaming || reset.isPending} onReset={handleReset} />}
      </div>
      {snapshot && (
        <footer className="border-t border-zinc-100 px-4 py-2.5 text-[11px] text-zinc-500">
          {formatTokens(Math.max(0, snapshot.budget_tokens - snapshot.used_tokens - snapshot.reserved_output_tokens))} until
          older messages are summarized
        </footer>
      )}
      {confirm.dialog}
    </aside>
  );
};
