import type { ContextSection } from "@/types/conversationContext";

/** One color per context part, shared by the usage bar and the section list. */
export const SECTION_COLORS: Record<ContextSection["key"], string> = {
  instructions: "bg-zinc-700",
  skills: "bg-indigo-400",
  subagents: "bg-fuchsia-400",
  tools: "bg-sky-500",
  memories: "bg-violet-500",
  tool_results: "bg-amber-500",
  summary: "bg-emerald-500",
  working_state: "bg-teal-400",
  history: "bg-blue-600",
  question: "bg-rose-400",
};

/** Formats a token count compactly (12 400 -> "12.4K"). */
export function formatTokens(tokens: number): string {
  if (tokens >= 1000) {
    const thousands = tokens / 1000;
    return `${thousands >= 100 ? Math.round(thousands) : thousands.toFixed(1)}K`;
  }
  return String(Math.max(0, Math.round(tokens)));
}

/** Share of the context budget, one decimal ("2.5%"). */
export function formatShare(tokens: number, budget: number): string {
  return `${((Math.max(0, tokens) / Math.max(1, budget)) * 100).toFixed(1)}%`;
}
