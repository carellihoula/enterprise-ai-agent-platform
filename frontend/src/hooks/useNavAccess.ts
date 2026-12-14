/**
 * Which pages of the app the current workspace role may open.
 *
 * The backend enforces every permission; this keeps the interface from offering pages and
 * actions that would only answer 403, so a member sees an app made for chatting with agents.
 */

import { useCallback } from "react";
import { useAuth } from "@/contexts/AuthContext";
import type { NavTabId } from "@/components/sidebar/types";

/** Permission needed to open each page; pages not listed are open to every member. */
export const TAB_PERMISSIONS: Partial<Record<NavTabId, string>> = {
  agents: "agents:read",
  chat: "chat:run",
  subagents: "agents:write",
  workflows: "agents:write",
  skills: "agents:write",
  tools: "agents:write",
  evaluations: "agents:write",
  mcp: "mcp:manage",
  models: "models:manage",
  api: "apikeys:manage",
  logs: "observability:read",
  usage: "observability:read",
};

/** Who can usually grant each permission, for the "access restricted" message. */
export const PERMISSION_HOLDERS: Record<string, string> = {
  "agents:write": "builders, admins and owners",
  "mcp:manage": "admins and owners",
  "models:manage": "admins and owners",
  "apikeys:manage": "admins and owners",
  "observability:read": "builders, admins and owners",
};

/**
 * Returns the page access of the active role.
 *
 * Returns:
 *   canOpen: Whether a page may be opened.
 *   canBuild: Whether the role builds agents (creates, edits, tests drafts).
 */
export function useNavAccess() {
  const { hasPermission } = useAuth();
  const canOpen = useCallback(
    (tab: NavTabId) => {
      const permission = TAB_PERMISSIONS[tab];
      return !permission || hasPermission(permission);
    },
    [hasPermission],
  );
  return { canOpen, canBuild: hasPermission("agents:write") };
}
