import React from "react";
import { Eraser, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { ContextResetTarget, ConversationContext } from "@/types/conversationContext";

interface ContextActionsProps {
  context: ConversationContext;
  disabled: boolean;
  onReset: (target: ContextResetTarget) => void;
}

/**
 * Clears what the conversation keeps between turns.
 */
export const ContextActions: React.FC<ContextActionsProps> = ({ context, disabled, onReset }) => {
  const hasState = Object.keys(context.working_state).length > 0;
  const sendable = context.total_messages - context.context_start;

  return (
    <div className="space-y-2">
      <h4 className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">Manage</h4>
      <div className="grid grid-cols-1 gap-1.5">
        <Button
          variant="outline"
          size="sm"
          className="h-8 justify-start gap-2 text-xs"
          disabled={disabled || !context.rolling_summary}
          onClick={() => onReset("summary")}
          title="Older messages are sent as they are again, until a new summary is written"
        >
          <Eraser className="h-3.5 w-3.5" /> Clear the summary
        </Button>
        <Button
          variant="outline"
          size="sm"
          className="h-8 justify-start gap-2 text-xs"
          disabled={disabled || !hasState}
          onClick={() => onReset("working_state")}
          title="Forget the facts kept from tool results"
        >
          <Eraser className="h-3.5 w-3.5" /> Clear the working state
        </Button>
        <Button
          variant="outline"
          size="sm"
          className="h-8 justify-start gap-2 text-xs"
          disabled={disabled || sendable <= 0}
          onClick={() => onReset("all")}
          title="Keep the messages on screen, but stop sending them to the agent"
        >
          <RotateCcw className="h-3.5 w-3.5" /> Start fresh
        </Button>
      </div>
    </div>
  );
};
