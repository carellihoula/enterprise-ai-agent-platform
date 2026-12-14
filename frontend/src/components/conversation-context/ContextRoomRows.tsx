import React from "react";
import type { ContextSnapshot } from "@/types/conversationContext";
import { formatShare, formatTokens } from "./sectionStyles";

interface ContextRoomRowsProps {
  snapshot: ContextSnapshot;
}

/**
 * Room that is not filled by the context: kept for the answer, and still free before older
 * messages are summarized.
 */
export const ContextRoomRows: React.FC<ContextRoomRowsProps> = ({ snapshot }) => {
  const budget = snapshot.budget_tokens;
  const free = Math.max(0, budget - snapshot.used_tokens - snapshot.reserved_output_tokens);
  const rows = [
    { label: "Reserved for the answer", tokens: snapshot.reserved_output_tokens, swatch: "bg-zinc-300" },
    { label: "Free space", tokens: free, swatch: "bg-zinc-100 border border-zinc-200" },
  ];
  return (
    <>
      {rows.map((row) => (
        <div key={row.label} className="flex items-center gap-2 border-b border-zinc-100 px-1 py-2 pl-[22px] last:border-0">
          <span className={`h-2.5 w-2.5 shrink-0 rounded-[3px] ${row.swatch}`} />
          <span className="flex-1 truncate text-xs text-zinc-600">{row.label}</span>
          <span className="w-12 text-right font-mono text-[11px] text-zinc-700">{formatTokens(row.tokens)}</span>
          <span className="w-12 text-right font-mono text-[11px] text-zinc-400">{formatShare(row.tokens, budget)}</span>
        </div>
      ))}
    </>
  );
};
