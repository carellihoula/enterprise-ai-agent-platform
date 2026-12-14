/** One part of the context sent with a turn (instructions, tools, memories, history...). */
export interface ContextSection {
  key: "instructions" | "tools" | "memories" | "tool_results" | "summary" | "working_state" | "history" | "question";
  label: string;
  tokens: number;
  /** Preview of the block as the agent read it. */
  text?: string;
  /** Tool names, or memories with their ids. */
  items?: { id?: string; name?: string; type?: string; content?: string }[];
}

/** Breakdown of the context sent with the latest turn. */
export interface ContextSnapshot {
  model: string | null;
  budget_tokens: number;
  reserved_output_tokens: number;
  history_budget_tokens: number;
  used_tokens: number;
  sections: ContextSection[];
  messages: { total: number; cleared: number; summarized: number; sent: number; left_out: number };
  /** The conversation changed (reset, edit) since this turn was sent. */
  outdated: boolean;
}

export interface ConversationContext {
  snapshot: ContextSnapshot | null;
  rolling_summary: string | null;
  summary_message_count: number;
  working_state: Record<string, unknown>;
  total_messages: number;
  context_start: number;
}

export type ContextResetTarget = "summary" | "working_state" | "all";
