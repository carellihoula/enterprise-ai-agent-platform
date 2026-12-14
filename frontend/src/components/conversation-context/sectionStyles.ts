import type { ContextSection } from "@/types/conversationContext";

/** One color per context part, shared by the usage bar and the section list. */
export const SECTION_COLORS: Record<ContextSection["key"], string> = {
  instructions: "bg-zinc-800",
  tools: "bg-sky-500",
  memories: "bg-violet-500",
  tool_results: "bg-amber-500",
  summary: "bg-emerald-500",
  working_state: "bg-teal-400",
  history: "bg-zinc-400",
  question: "bg-rose-400",
};

/** Formats a token count compactly (12 400 -> "12.4k"). */
export function formatTokens(tokens: number): string {
  return tokens >= 1000 ? `${(tokens / 1000).toFixed(1)}k` : String(tokens);
}
