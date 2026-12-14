import React from "react";
import type { ContextSnapshot } from "@/types/conversationContext";

interface ContextMessageCountsProps {
  counts: ContextSnapshot["messages"];
}

/**
 * Where the earlier messages of the conversation went on the latest turn.
 */
export const ContextMessageCounts: React.FC<ContextMessageCountsProps> = ({ counts }) => {
  const rows = [
    { label: "Sent as they are", value: counts.sent, hint: "The agent reads them word for word." },
    { label: "In the summary", value: counts.summarized, hint: "Condensed to save room; details may be lost." },
    { label: "Left out", value: counts.left_out, hint: "Too old for the room left, and not summarized yet." },
    { label: "Cleared by you", value: counts.cleared, hint: "Kept on screen, never sent again." },
  ].filter((row) => row.value > 0);

  return (
    <div className="space-y-1.5">
      <h4 className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
        Earlier messages ({counts.total})
      </h4>
      {rows.length === 0 ? (
        <p className="text-xs text-zinc-500">This was the first message of the conversation.</p>
      ) : (
        rows.map((row) => (
          <div key={row.label} className="flex items-baseline justify-between gap-2" title={row.hint}>
            <span className="text-xs text-zinc-700">{row.label}</span>
            <span className="font-mono text-[11px] text-zinc-500">{row.value}</span>
          </div>
        ))
      )}
    </div>
  );
};
