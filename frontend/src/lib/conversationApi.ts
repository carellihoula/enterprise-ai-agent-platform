/**
 * HTTP client for reshaping a conversation (`/sessions/{id}/rewind`, `/sessions/{id}/context`).
 */

import { API_BASE_URL, apiFetch } from "@/lib/api";
import type { ChatAttachment } from "@/types/chat";
import type { ContextResetTarget, ConversationContext } from "@/types/conversationContext";

/**
 * Extracts the server error message, falling back to a generic one.
 */
async function errorMessage(res: Response, fallback: string): Promise<string> {
  try {
    const json = await res.json();
    return json.error?.message || json.message || json.detail || fallback;
  } catch {
    return fallback;
  }
}

/**
 * Drops a conversation from the question at `keepCount` onwards, so it can be sent again
 * (regenerate) or replaced (edit). Returns that question's attachments, to send with it.
 */
export async function rewindSession(sessionId: string, keepCount: number): Promise<ChatAttachment[]> {
  const res = await apiFetch(`${API_BASE_URL}/sessions/${sessionId}/rewind`, {
    method: "POST",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ keep_count: keepCount }),
  });
  if (!res.ok) throw new Error(await errorMessage(res, `Failed to rewind the conversation (${res.status})`));
  const json = (await res.json()) as { attachments: ChatAttachment[] };
  return json.attachments;
}

/** Loads what the conversation sends to its agent and how full that context is. */
export async function fetchConversationContext(sessionId: string): Promise<ConversationContext> {
  const res = await apiFetch(`${API_BASE_URL}/sessions/${sessionId}/context`, { cache: "no-store" });
  if (!res.ok) throw new Error(await errorMessage(res, `Failed to load the context (${res.status})`));
  return (await res.json()) as ConversationContext;
}

/** Clears the summary, the working state, or the whole history ("all") from the context. */
export async function resetConversationContext(
  sessionId: string,
  target: ContextResetTarget,
): Promise<ConversationContext> {
  const res = await apiFetch(`${API_BASE_URL}/sessions/${sessionId}/context/reset`, {
    method: "POST",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target }),
  });
  if (!res.ok) throw new Error(await errorMessage(res, `Failed to reset the context (${res.status})`));
  return (await res.json()) as ConversationContext;
}

/** Deletes a long-term memory, so it is no longer recalled in any conversation. */
export async function forgetMemory(memoryId: string): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/memories/${memoryId}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await errorMessage(res, `Failed to forget the memory (${res.status})`));
}
