/**
 * HTTP client for the workspace skills endpoints (`/skills`).
 */

import { API_BASE_URL, apiFetch } from "@/lib/api";
import type { Skill, SkillPayload } from "@/types/skill";

const BASE = `${API_BASE_URL}/skills`;

/**
 * Extracts the server error message, falling back to a generic one.
 */
async function errorMessage(res: Response, fallback: string): Promise<string> {
  try {
    const json = await res.json();
    return json.error?.message || json.message || json.detail?.[0]?.msg || json.detail || fallback;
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
  return (res.status === 204 ? undefined : await res.json()) as T;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export function fetchSkills(): Promise<Skill[]> {
  return request(BASE, {}, "Failed to load skills");
}

export function createSkill(payload: SkillPayload): Promise<Skill> {
  return request(BASE, json("POST", payload), "Failed to create the skill");
}

export function updateSkill(id: string, payload: SkillPayload): Promise<Skill> {
  return request(`${BASE}/${id}`, json("PUT", payload), "Failed to save the skill");
}

export function deleteSkill(id: string): Promise<void> {
  return request(`${BASE}/${id}`, { method: "DELETE" }, "Failed to delete the skill");
}

/**
 * Creates a skill from a SKILL.md file (frontmatter with name and description).
 */
export function importSkill(file: File): Promise<Skill> {
  const body = new FormData();
  body.append("file", file);
  return request(`${BASE}/import`, { method: "POST", body }, "Failed to import the skill");
}

export interface ParsedSkillText {
  name: string;
  description: string;
  instructions: string;
}

/**
 * Splits a pasted SKILL.md text into name, description and instructions (nothing is saved).
 */
export function parseSkillText(content: string): Promise<ParsedSkillText> {
  return request(`${BASE}/parse`, json("POST", { content }), "Failed to read the frontmatter");
}
