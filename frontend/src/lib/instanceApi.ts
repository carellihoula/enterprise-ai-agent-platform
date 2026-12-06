/**
 * HTTP client for the instance administration endpoints (`/admin/instance`).
 */

import { API_BASE_URL, apiFetch } from "@/lib/api";
import type {
  CheckResult,
  InstanceStatus,
  InstanceUser,
  ResetLink,
  SmtpSettings,
  SmtpSettingsResponse,
  SsoSettings,
  SsoSettingsResponse,
} from "@/types/instance";

const BASE = `${API_BASE_URL}/admin/instance`;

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
    throw new Error(message);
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
export const listInstanceUsers = () => call<InstanceUser[]>("/users");
export const createResetLink = (userId: string) =>
  call<ResetLink>(`/users/${userId}/password-reset-link`, { method: "POST" });
