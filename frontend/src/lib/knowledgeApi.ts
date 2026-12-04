/**
 * HTTP client for the knowledge base endpoints (`/knowledge-bases`).
 */

import { API_BASE_URL, apiFetch } from "@/lib/api";
import type {
  KnowledgeBase,
  KnowledgeBaseCreatePayload,
  KnowledgeBaseUpdatePayload,
  KnowledgeDocument,
  KnowledgeSearchHit,
  KnowledgeUploadResult,
  VisionConfig,
  VisionConfigPayload,
} from "@/types/knowledge";

const BASE = `${API_BASE_URL}/knowledge-bases`;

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
 * Performs a JSON request and throws with the server message on failure.
 */
async function request<T>(url: string, init: RequestInit, fallback: string): Promise<T> {
  const res = await apiFetch(url, { cache: "no-store", ...init });
  if (!res.ok) throw new Error(await errorMessage(res, `${fallback} (${res.status})`));
  return (res.status === 204 ? undefined : await res.json()) as T;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export function fetchKnowledgeBases(agentId: string): Promise<KnowledgeBase[]> {
  return request(`${BASE}?agent_id=${encodeURIComponent(agentId)}`, {}, "Failed to load knowledge bases");
}

export function createKnowledgeBase(payload: KnowledgeBaseCreatePayload): Promise<KnowledgeBase> {
  return request(BASE, json("POST", payload), "Failed to create the knowledge base");
}

export function updateKnowledgeBase(
  kbId: string,
  payload: KnowledgeBaseUpdatePayload,
): Promise<KnowledgeBase> {
  return request(`${BASE}/${kbId}`, json("PATCH", payload), "Failed to update the knowledge base");
}

export function deleteKnowledgeBase(kbId: string): Promise<void> {
  return request(`${BASE}/${kbId}`, { method: "DELETE" }, "Failed to delete the knowledge base");
}

export function reindexKnowledgeBase(kbId: string): Promise<KnowledgeBase> {
  return request(`${BASE}/${kbId}/reindex`, { method: "POST" }, "Failed to start reindexing");
}

export function fetchKnowledgeDocuments(kbId: string): Promise<KnowledgeDocument[]> {
  return request(`${BASE}/${kbId}/documents`, {}, "Failed to load documents");
}

export function uploadKnowledgeDocument(kbId: string, file: File): Promise<KnowledgeUploadResult> {
  const formData = new FormData();
  formData.append("file", file);
  return request(
    `${BASE}/${kbId}/documents`,
    { method: "POST", body: formData },
    `Failed to upload ${file.name}`,
  );
}

export function retryKnowledgeDocument(kbId: string, documentId: string): Promise<KnowledgeDocument> {
  return request(
    `${BASE}/${kbId}/documents/${documentId}/retry`,
    { method: "POST" },
    "Failed to retry indexing",
  );
}

export function deleteKnowledgeDocument(kbId: string, documentId: string): Promise<void> {
  return request(
    `${BASE}/${kbId}/documents/${documentId}`,
    { method: "DELETE" },
    "Failed to delete the document",
  );
}

export async function searchKnowledgeBase(
  kbId: string,
  query: string,
  topK?: number,
): Promise<KnowledgeSearchHit[]> {
  const result = await request<{ hits: KnowledgeSearchHit[] }>(
    `${BASE}/${kbId}/search`,
    json("POST", { query, top_k: topK ?? null }),
    "Search failed",
  );
  return result.hits;
}

const SETTINGS = `${API_BASE_URL}/knowledge`;

export function fetchVisionConfig(): Promise<VisionConfig | null> {
  return request(`${SETTINGS}/vision`, {}, "Failed to load the vision model");
}

export function saveVisionConfig(payload: VisionConfigPayload): Promise<VisionConfig> {
  return request(`${SETTINGS}/vision`, json("PUT", payload), "Failed to save the vision model");
}

export function clearVisionConfig(): Promise<void> {
  return request(`${SETTINGS}/vision`, { method: "DELETE" }, "Failed to turn vision off");
}
