/**
 * Builds the workspace members and groups offered by the usage scope selector.
 */

import { useMemo } from "react";
import type { ComboboxOption } from "@/components/ui/combobox";
import { useIsPersonalWorkspace } from "./useIsPersonalWorkspace";
import { useWorkspaceGroups, useWorkspaceMembers } from "./useWorkspaceDirectory";

/** Member or group option; label is the full name (or email), keywords add the email. */
export type ScopeOption = ComboboxOption;

export interface UseScopeOptionsResult {
  users: ScopeOption[];
  groups: ScopeOption[];
  isLoading: boolean;
}

const byLabel = (a: ScopeOption, b: ScopeOption) => a.label.localeCompare(b.label);

/**
 * Members and groups of the active workspace, sorted by display name. Reuses the cached
 * lists of the Settings page, so no extra request is made when both pages are visited.
 */
export function useScopeOptions(): UseScopeOptionsResult {
  const isPersonal = useIsPersonalWorkspace();
  // [Workspace Type] Personal workspaces have no scope selector, so skip both requests
  const members = useWorkspaceMembers();
  const groups = useWorkspaceGroups(!isPersonal);

  const users = useMemo(
    () =>
      (isPersonal ? [] : (members.data ?? []))
        .map((m) => ({
          id: m.user_id,
          label: m.full_name?.trim() || m.email,
          keywords: [m.full_name?.trim() ?? "", m.email].filter(Boolean),
        }))
        .sort(byLabel),
    [members.data, isPersonal],
  );
  const groupOptions = useMemo(
    () =>
      (groups.data ?? [])
        .map((g) => ({
          id: g.id,
          label: g.name,
          keywords: [g.name, g.description ?? ""].filter(Boolean),
        }))
        .sort(byLabel),
    [groups.data],
  );

  return { users, groups: groupOptions, isLoading: members.isLoading || groups.isLoading };
}
