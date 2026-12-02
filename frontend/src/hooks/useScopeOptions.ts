/**
 * Loads the workspace members and groups offered by the usage scope selector.
 */

import { useCallback } from "react";
import type { ComboboxOption } from "@/components/ui/combobox";
import { useAuth } from "@/contexts/AuthContext";
import { listWorkspaceGroups, listWorkspaceMembers } from "@/lib/api";
import { useKeyedQuery } from "./useKeyedQuery";

/** Member or group option; label is the full name (or email), keywords add the email. */
export type ScopeOption = ComboboxOption;

export interface UseScopeOptionsResult {
  users: ScopeOption[];
  groups: ScopeOption[];
  isLoading: boolean;
}

/**
 * Fetches members and groups of the active workspace, sorted by display name.
 */
export function useScopeOptions(): UseScopeOptionsResult {
  const { activeWorkspaceId } = useAuth();

  const fetchOptions = useCallback(async () => {
    if (!activeWorkspaceId) return { users: [], groups: [] };
    // [Resilience] A missing permission on one list must not hide the other
    const [members, groups] = await Promise.all([
      listWorkspaceMembers(activeWorkspaceId).catch(() => []),
      listWorkspaceGroups(activeWorkspaceId).catch(() => []),
    ]);
    const byLabel = (a: ScopeOption, b: ScopeOption) => a.label.localeCompare(b.label);
    return {
      users: members
        .map((m) => ({
          id: m.user_id,
          label: m.full_name?.trim() || m.email,
          keywords: [m.full_name?.trim() ?? "", m.email].filter(Boolean),
        }))
        .sort(byLabel),
      groups: groups
        .map((g) => ({
          id: g.id,
          label: g.name,
          keywords: [g.name, g.description ?? ""].filter(Boolean),
        }))
        .sort(byLabel),
    };
  }, [activeWorkspaceId]);

  const query = useKeyedQuery(
    activeWorkspaceId ? `scope-options|${activeWorkspaceId}` : null,
    fetchOptions,
    "Failed to load members and groups.",
  );

  return {
    users: query.data?.users ?? [],
    groups: query.data?.groups ?? [],
    isLoading: query.isLoading,
  };
}
