/**
 * HTTP client for the instance administration endpoints (`/admin/instance`).
 */

import { API_BASE_URL, apiFetch } from "@/lib/api";
import type {
  CheckResult,
  InstanceStatus,
  DeactivationResult,
  DeletionResult,
  ExportSettings,
  ExportSettingsResponse,
  InstanceUser,
  ResetLink,
  ScimSettings,
  SmtpSettings,
  SmtpSettingsResponse,
  SsoSettings,
  SsoSettingsResponse,
} from "@/types/instance";

const BASE = `${API_BASE_URL}/admin/instance`;

/** Error from an instance administration request, with its HTTP status (403: not an admin). */
export class InstanceApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

/**
 * Sends a request and returns the parsed JSON, throwing the server message on failure.
 */
async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await apiFetch(`${BASE}${path}`, {
    cache: "no-store",
    ...init,
    headers: init.body ? { "Content-Type": "application/json" } : undefined,
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const json = await res.json();
      message = json.error?.message || json.message || json.detail || message;
    } catch {
      // [Non-JSON Error] Keep the generic message when the body is not JSON
    }
    throw new InstanceApiError(message, res.status);
  }
  return res.json();
}

export const getInstanceStatus = () => call<InstanceStatus>("/status");
export const getSsoSettings = () => call<SsoSettingsResponse>("/sso");
export const saveSsoSettings = (body: SsoSettings) =>
  call<SsoSettingsResponse>("/sso", { method: "PUT", body: JSON.stringify(body) });
export const testSso = () => call<CheckResult>("/sso/test", { method: "POST" });
export const getSmtpSettings = () => call<SmtpSettingsResponse>("/smtp");
export const saveSmtpSettings = (body: SmtpSettings) =>
  call<SmtpSettingsResponse>("/smtp", { method: "PUT", body: JSON.stringify(body) });
export const testSmtp = () => call<CheckResult>("/smtp/test", { method: "POST" });
export const getExportSettings = () => call<ExportSettingsResponse>("/observability-export");
export const saveExportSettings = (body: ExportSettings) =>
  call<ExportSettingsResponse>("/observability-export", {
    method: "PUT",
    body: JSON.stringify(body),
  });
export const testExport = () =>
  call<CheckResult>("/observability-export/test", { method: "POST" });
export const listInstanceUsers = () => call<InstanceUser[]>("/users");
export const createResetLink = (userId: string) =>
  call<ResetLink>(`/users/${userId}/password-reset-link`, { method: "POST" });
export const deactivateUser = (userId: string) =>
  call<DeactivationResult>(`/users/${userId}/deactivate`, { method: "POST" });
export const reactivateUser = (userId: string) =>
  call<InstanceUser>(`/users/${userId}/reactivate`, { method: "POST" });
export const deleteUser = (userId: string) =>
  call<DeletionResult>(`/users/${userId}`, { method: "DELETE" });
export const getScimSettings = () => call<ScimSettings>("/scim");
export const createScimToken = () => call<ScimSettings>("/scim/token", { method: "POST" });
export const revokeScimToken = () => call<ScimSettings>("/scim/token", { method: "DELETE" });
