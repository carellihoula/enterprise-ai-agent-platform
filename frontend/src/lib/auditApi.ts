/**
 * HTTP client for a workspace's audit log: pages, people and exports.
 */

import { API_BASE_URL, apiFetch } from "@/lib/api";
import type { AuditActor, AuditFilterState, AuditLogPage, AuditPeriod } from "@/types/audit";

const PERIOD_HOURS: Record<Exclude<AuditPeriod, "all">, number> = {
  "24h": 24,
  "7d": 24 * 7,
  "30d": 24 * 30,
  "90d": 24 * 90,
};

/**
 * Turns the filters into query parameters shared by the list and the export.
 *
 * `since` is rounded down to the minute so the query key stays stable between renders.
 */
function filterParams(filters: AuditFilterState): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.family !== "all") params.set("action", filters.family);
  if (filters.actorId !== "all") params.set("actor_user_id", filters.actorId);
  if (filters.period !== "all") {
    const minute = Math.floor(Date.now() / 60_000) * 60_000;
    params.set("since", new Date(minute - PERIOD_HOURS[filters.period] * 3_600_000).toISOString());
  }
  return params;
}

/**
 * Throws the server message of a failed response.
 */
async function fail(res: Response, fallback: string): Promise<never> {
  let message = `${fallback} (${res.status})`;
  try {
    const json = await res.json();
    message = json.error?.message || json.message || json.detail || message;
  } catch {
    // [Non-JSON Error] Keep the generic message when the body is not JSON
  }
  throw new Error(message);
}

/**
 * Loads one page of events.
 */
export async function fetchAuditPage(
  workspaceId: string,
  filters: AuditFilterState,
  cursor: string | null,
): Promise<AuditLogPage> {
  const params = filterParams(filters);
  params.set("limit", "50");
  if (cursor) params.set("cursor", cursor);
  const res = await apiFetch(`${API_BASE_URL}/workspaces/${workspaceId}/audit-logs?${params}`, {
    cache: "no-store",
  });
  if (!res.ok) await fail(res, "Failed to load the audit log");
  return res.json();
}

/**
 * Loads the people who appear in the log, former members included.
 */
export async function fetchAuditActors(workspaceId: string): Promise<AuditActor[]> {
  const res = await apiFetch(`${API_BASE_URL}/workspaces/${workspaceId}/audit-logs/actors`, {
    cache: "no-store",
  });
  if (!res.ok) await fail(res, "Failed to load people");
  return res.json();
}

/**
 * Downloads the filtered events as a file, named by the server.
 */
export async function downloadAuditExport(
  workspaceId: string,
  filters: AuditFilterState,
  format: "csv" | "json",
): Promise<void> {
  const params = filterParams(filters);
  params.set("format", format);
  const res = await apiFetch(`${API_BASE_URL}/workspaces/${workspaceId}/audit-logs/export?${params}`, {
    cache: "no-store",
  });
  if (!res.ok) await fail(res, "Export failed");
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? `audit-log.${format}`;
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
