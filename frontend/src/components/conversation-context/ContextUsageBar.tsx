import React from "react";
import type { ContextSnapshot } from "@/types/conversationContext";
import { SECTION_COLORS, formatTokens } from "./sectionStyles";

interface ContextUsageBarProps {
  snapshot: ContextSnapshot;
}

/**
 * How full the context was on the latest turn: one segment per part, plus the room kept for
 * the answer.
 */
export const ContextUsageBar: React.FC<ContextUsageBarProps> = ({ snapshot }) => {
  const total = Math.max(snapshot.budget_tokens, snapshot.used_tokens + snapshot.reserved_output_tokens);
  const percent = Math.round((snapshot.used_tokens / snapshot.budget_tokens) * 100);
  const width = (tokens: number) => `${Math.max(0.5, (tokens / total) * 100)}%`;

  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between">
        <span className="text-sm font-semibold text-zinc-900">
          {formatTokens(snapshot.used_tokens)} <span className="font-normal text-zinc-500">/ {formatTokens(snapshot.budget_tokens)} tokens</span>
        </span>
        <span className="text-xs font-mono text-zinc-500">{percent}%</span>
      </div>
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-zinc-100" role="img" aria-label={`Context ${percent}% full`}>
        {snapshot.sections
          .filter((s) => s.tokens > 0)
          .map((s) => (
            <div key={s.key} className={SECTION_COLORS[s.key]} style={{ width: width(s.tokens) }} title={`${s.label}: ${s.tokens} tokens`} />
          ))}
        <div
          className="bg-[repeating-linear-gradient(45deg,#e4e4e7_0,#e4e4e7_3px,transparent_3px,transparent_6px)]"
          style={{ width: width(snapshot.reserved_output_tokens) }}
          title={`Reserved for the answer: ${snapshot.reserved_output_tokens} tokens`}
        />
      </div>
      <p className="text-[11px] text-zinc-500">
        Estimated from the latest message{snapshot.model ? ` sent to ${snapshot.model}` : ""}.{" "}
        {formatTokens(snapshot.reserved_output_tokens)} tokens stay free for the answer.
      </p>
    </div>
  );
};
