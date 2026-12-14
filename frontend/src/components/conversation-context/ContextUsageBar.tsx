import React from "react";
import { Info } from "lucide-react";
import type { ContextSnapshot } from "@/types/conversationContext";
import { SECTION_COLORS, formatTokens } from "./sectionStyles";

interface ContextUsageBarProps {
  snapshot: ContextSnapshot;
}

const COUNTING_NOTE: Record<ContextSnapshot["counting"], string> = {
  exact: "Exact counts from the model's tokenizer and the provider's billed input.",
  scaled: "Exact total billed by the provider; the split by part is estimated for this model.",
  estimated: "Estimated sizes; exact figures appear once the provider reports the turn.",
};

/**
 * How full the context was on the latest turn: one segment per part, the room kept for the
 * answer, and the threshold at which older messages get summarized.
 */
export const ContextUsageBar: React.FC<ContextUsageBarProps> = ({ snapshot }) => {
  const budget = snapshot.budget_tokens;
  const percent = Math.round((snapshot.used_tokens / budget) * 100);
  const width = (tokens: number) => `${Math.min(100, Math.max(0.4, (tokens / budget) * 100))}%`;

  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between">
        <span className="text-sm font-semibold text-zinc-900">{percent}% used</span>
        <span className="font-mono text-xs text-zinc-500">
          {formatTokens(snapshot.used_tokens)} / {formatTokens(budget)}
        </span>
      </div>
      <div
        className="flex h-2 w-full gap-px overflow-hidden rounded-full bg-zinc-100"
        role="img"
        aria-label={`Context ${percent}% full`}
      >
        {snapshot.sections
          .filter((s) => s.tokens > 0)
          .map((s) => (
            <div key={s.key} className={SECTION_COLORS[s.key]} style={{ width: width(s.tokens) }} title={`${s.label}: ${s.tokens} tokens`} />
          ))}
        <div className="bg-zinc-300" style={{ width: width(snapshot.reserved_output_tokens) }} title="Reserved for the answer" />
      </div>
      <p className="flex items-start gap-1.5 text-[11px] leading-relaxed text-zinc-500">
        <Info className="mt-0.5 h-3 w-3 shrink-0" />
        <span>
          {COUNTING_NOTE[snapshot.counting]} Older messages are summarized once the context passes{" "}
          {formatTokens(budget)} tokens{snapshot.model ? ` (${snapshot.model})` : ""}.
          {snapshot.context_window
            ? ` The model accepts up to ${formatTokens(snapshot.context_window)} tokens.`
            : ""}
        </span>
      </p>
    </div>
  );
};
