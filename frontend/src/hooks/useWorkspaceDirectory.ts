/**
 * Cached workspace members and groups, shared by Settings and the usage scope selector.
 */

import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { listWorkspaceGroups, listWorkspaceMembers } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

/**
 * Members of the active workspace.
 *
 * @param enabled - False to skip the request, e.g. for a checklist hidden to this person.
 */
export function useWorkspaceMembers(enabled = true) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.members(activeWorkspaceId),
    queryFn: () => listWorkspaceMembers(activeWorkspaceId as string),
    enabled: enabled && activeWorkspaceId !== null,
  });
}

/**
 * Groups of the active workspace.
 *
 * @param enabled - False to skip the request, e.g. in personal workspaces without groups.
 */
export function useWorkspaceGroups(enabled = true) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.groups(activeWorkspaceId),
    queryFn: () => listWorkspaceGroups(activeWorkspaceId as string),
    enabled: enabled && activeWorkspaceId !== null,
  });
}
