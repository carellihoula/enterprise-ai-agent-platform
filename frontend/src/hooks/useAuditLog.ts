/**
 * Audit log data for one workspace: event pages for the current filters, and the people
 * who appear in it.
 */

import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { fetchAuditActors, fetchAuditPage } from "@/lib/auditApi";
import { queryKeys } from "@/lib/queryKeys";
import type { AuditFilterState } from "@/types/audit";

/**
 * Loads events page by page, newest first.
 *
 * @param workspaceId - Workspace whose log is read.
 * @param filters - Current filters; changing them keeps the previous rows until new ones arrive.
 * @returns The infinite query, with every loaded event flattened in `events`.
 */
export function useAuditLog(workspaceId: string, filters: AuditFilterState) {
  const query = useInfiniteQuery({
    queryKey: queryKeys.auditLogs(workspaceId, filters.family, filters.actorId, filters.period),
    queryFn: ({ pageParam }) => fetchAuditPage(workspaceId, filters, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    placeholderData: keepPreviousData,
  });
  const events = query.data?.pages.flatMap((page) => page.items) ?? [];
  return { ...query, events };
}

/**
 * Loads the people offered in the person filter.
 *
 * @param workspaceId - Workspace whose log is read.
 * @returns The people query.
 */
export function useAuditActors(workspaceId: string) {
  return useQuery({
    queryKey: queryKeys.auditActors(workspaceId),
    queryFn: () => fetchAuditActors(workspaceId),
  });
}
