/**
 * HTTP client for agent evaluations (`/evals/...`): datasets, cases, runs and comparisons.
 */

import { API_BASE_URL, apiFetch } from "@/lib/api";
import type {
  EvalAgentSummary,
  EvalCase,
  EvalCaseInput,
  EvalComparison,
  EvalDataset,
  EvalDatasetDetail,
  EvalDatasetSettings,
  EvalRunBrief,
  EvalRunCreate,
  EvalRunDetail,
} from "@/types/eval";

const BASE = `${API_BASE_URL}/evals`;

/**
 * Extracts the server error message, falling back to a generic one.
 */
async function errorMessage(res: Response, fallback: string): Promise<string> {
  try {
    const json = await res.json();
    const detail = Array.isArray(json.detail) ? json.detail[0]?.msg : json.detail;
    return json.error?.message || json.message || detail || fallback;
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
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const send = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: body === undefined ? undefined : JSON.stringify(body),
});

export function fetchEvalDatasets(agentId: string | null): Promise<EvalDataset[]> {
  const query = agentId ? `?agent_id=${encodeURIComponent(agentId)}` : "";
  return request(`${BASE}/datasets${query}`, {}, "Failed to load datasets");
}

export function fetchEvalDataset(datasetId: string): Promise<EvalDatasetDetail> {
  return request(`${BASE}/datasets/${datasetId}`, {}, "Failed to load the dataset");
}

export function createEvalDataset(
  payload: EvalDatasetSettings & { agent_id: string },
): Promise<EvalDatasetDetail> {
  return request(`${BASE}/datasets`, send("POST", payload), "Failed to create the dataset");
}

export function updateEvalDataset(
  datasetId: string,
  payload: EvalDatasetSettings,
): Promise<EvalDatasetDetail> {
  return request(`${BASE}/datasets/${datasetId}`, send("PUT", payload), "Failed to save the dataset");
}

export function deleteEvalDataset(datasetId: string): Promise<void> {
  return request(`${BASE}/datasets/${datasetId}`, send("DELETE"), "Failed to delete the dataset");
}

export function addEvalCase(datasetId: string, payload: EvalCaseInput): Promise<EvalCase> {
  return request(`${BASE}/datasets/${datasetId}/cases`, send("POST", payload), "Failed to add the case");
}

export function importEvalCases(
  datasetId: string,
  cases: EvalCaseInput[],
): Promise<EvalDatasetDetail> {
  return request(
    `${BASE}/datasets/${datasetId}/cases/import`,
    send("POST", { cases }),
    "Failed to import the cases",
  );
}

export function updateEvalCase(
  datasetId: string,
  caseId: string,
  payload: EvalCaseInput,
): Promise<EvalCase> {
  return request(
    `${BASE}/datasets/${datasetId}/cases/${caseId}`,
    send("PUT", payload),
    "Failed to save the case",
  );
}

export function deleteEvalCase(datasetId: string, caseId: string): Promise<void> {
  return request(
    `${BASE}/datasets/${datasetId}/cases/${caseId}`,
    send("DELETE"),
    "Failed to delete the case",
  );
}

export function launchEvalRun(datasetId: string, payload: EvalRunCreate): Promise<EvalRunBrief> {
  return request(`${BASE}/datasets/${datasetId}/runs`, send("POST", payload), "Failed to start the run");
}

export function fetchEvalRuns(datasetId: string | null): Promise<EvalRunBrief[]> {
  const query = datasetId ? `?dataset_id=${encodeURIComponent(datasetId)}` : "";
  return request(`${BASE}/runs${query}`, {}, "Failed to load runs");
}

export function fetchEvalRun(runId: string): Promise<EvalRunDetail> {
  return request(`${BASE}/runs/${runId}`, {}, "Failed to load the run");
}

export function cancelEvalRun(runId: string): Promise<EvalRunBrief> {
  return request(`${BASE}/runs/${runId}/cancel`, send("POST"), "Failed to stop the run");
}

export function deleteEvalRun(runId: string): Promise<void> {
  return request(`${BASE}/runs/${runId}`, send("DELETE"), "Failed to delete the run");
}

export function fetchEvalComparison(baseId: string, targetId: string): Promise<EvalComparison> {
  const query = `?base=${encodeURIComponent(baseId)}&target=${encodeURIComponent(targetId)}`;
  return request(`${BASE}/compare${query}`, {}, "Failed to compare the runs");
}

export function fetchEvalAgentSummary(agentId: string): Promise<EvalAgentSummary> {
  return request(`${BASE}/agents/${agentId}/summary`, {}, "Failed to load evaluations");
}
