/**
 * HTTP client for agent versioning (`/agents/{id}/versions` and `/agents/{id}/draft`).
 */

import { API_BASE_URL, apiFetch } from "@/lib/api";
import type {
  AgentVersionDetail,
  AgentVersionList,
  AgentVersionRestoreResult,
  AgentVersionSummary,
} from "@/types/version";

const base = (agentId: string) => `${API_BASE_URL}/agents/${agentId}`;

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
 * Performs a request and throws with the server message on failure.
 */
async function request<T>(url: string, init: RequestInit, fallback: string): Promise<T> {
  const res = await apiFetch(url, { cache: "no-store", ...init });
  if (!res.ok) throw new Error(await errorMessage(res, `${fallback} (${res.status})`));
  return (await res.json()) as T;
}

const post = (body?: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body ?? {}),
});

export function fetchAgentVersions(agentId: string): Promise<AgentVersionList> {
  return request(`${base(agentId)}/versions`, {}, "Failed to load versions");
}

/** Loads a version (UUID or number) or, with `draft`, the current draft. */
export function fetchAgentVersion(agentId: string, ref: string): Promise<AgentVersionDetail> {
  return request(`${base(agentId)}/versions/${encodeURIComponent(ref)}`, {}, "Failed to load the version");
}

export function publishAgentVersion(agentId: string, note: string | null): Promise<AgentVersionSummary> {
  return request(`${base(agentId)}/versions`, post({ note }), "Failed to publish");
}

/** Serves another version to chat traffic (rollback or roll forward). */
export function activateAgentVersion(agentId: string, versionId: string): Promise<AgentVersionList> {
  return request(`${base(agentId)}/versions/${versionId}/activate`, post(), "Failed to activate the version");
}

/** Copies a version's configuration into the draft. */
export function restoreAgentVersion(
  agentId: string,
  versionId: string
): Promise<AgentVersionRestoreResult> {
  return request(`${base(agentId)}/versions/${versionId}/restore`, post(), "Failed to restore the version");
}

/** Throws away unpublished draft changes. */
export function discardAgentDraft(agentId: string): Promise<AgentVersionRestoreResult> {
  return request(`${base(agentId)}/draft/discard`, post(), "Failed to discard the draft");
}
