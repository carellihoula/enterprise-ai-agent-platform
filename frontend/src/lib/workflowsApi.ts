/**
 * HTTP client for workflows (`/workflows/...`): the workflows themselves and their runs.
 */

import { API_BASE_URL, apiFetch } from "@/lib/api";
import type {
  WorkflowDetail,
  WorkflowRunBrief,
  WorkflowRunDetail,
  WorkflowSummary,
  WorkflowUpdate,
} from "@/types/workflow";

const BASE = `${API_BASE_URL}/workflows`;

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

export function fetchWorkflows(): Promise<WorkflowSummary[]> {
  return request(BASE, {}, "Failed to load workflows");
}

export function fetchWorkflow(workflowId: string): Promise<WorkflowDetail> {
  return request(`${BASE}/${workflowId}`, {}, "Failed to load the workflow");
}

export function createWorkflow(name: string, description: string | null): Promise<WorkflowDetail> {
  return request(BASE, send("POST", { name, description }), "Failed to create the workflow");
}

export function updateWorkflow(workflowId: string, payload: WorkflowUpdate): Promise<WorkflowDetail> {
  return request(`${BASE}/${workflowId}`, send("PUT", payload), "Failed to save the workflow");
}

export function deleteWorkflow(workflowId: string): Promise<void> {
  return request(`${BASE}/${workflowId}`, send("DELETE"), "Failed to delete the workflow");
}

export function fetchWorkflowRuns(workflowId: string): Promise<WorkflowRunBrief[]> {
  return request(`${BASE}/${workflowId}/runs`, {}, "Failed to load the runs");
}

export function fetchWorkflowRun(workflowId: string, runId: string): Promise<WorkflowRunDetail> {
  return request(`${BASE}/${workflowId}/runs/${runId}`, {}, "Failed to load the run");
}

export function launchWorkflowRun(workflowId: string, input: string): Promise<WorkflowRunDetail> {
  return request(`${BASE}/${workflowId}/runs`, send("POST", { input }), "Failed to start the run");
}

export function cancelWorkflowRun(workflowId: string, runId: string): Promise<WorkflowRunDetail> {
  return request(`${BASE}/${workflowId}/runs/${runId}/cancel`, send("POST"), "Failed to stop the run");
}
