/**
 * Tells whether the active workspace is a single-user personal workspace.
 */

import { useAuth } from "@/contexts/AuthContext";

/**
 * Personal workspaces have no collaborators: no invitations, groups, or per-user scopes.
 * Mirrors the backend rule in `app/services/workspace_policy.py`.
 */
export function useIsPersonalWorkspace(): boolean {
  const { activeWorkspace } = useAuth();
  return activeWorkspace?.plan_tier === "personal";
}
