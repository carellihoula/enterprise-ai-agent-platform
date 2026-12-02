/**
 * Paginated loading of individual LLM calls with an optional status filter, cached by
 * React Query and with the page kept across navigation.
 */

import { useCallback } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { fetchLlmCalls } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import { useViewState } from "@/lib/viewStateStore";
import { LlmCallItem, ObservabilityWindow, observabilityWindowKey } from "@/types/observability";

export const LLM_CALLS_PAGE_SIZE = 25;

export type CallStatusFilter = "all" | "ok" | "error" | "cancelled";

export interface UseLlmCallsResult {
  items: LlmCallItem[];
  total: number;
  page: number;
  setPage: (page: number) => void;
  isLoading: boolean;
  error: string | null;
}

/**
 * Loads one page of calls; the page resets whenever the window or filter changes.
 *
 * @param viewKey - Unique key of the page, used to remember the current page number.
 * @param timeWindow - Time window and scope.
 * @param statusFilter - Call status filter.
 */
export function useLlmCalls(
  viewKey: string,
  timeWindow: ObservabilityWindow,
  statusFilter: CallStatusFilter,
): UseLlmCallsResult {
  const { activeWorkspaceId } = useAuth();
  const [pageState, setPageState] = useViewState<{ key: string; page: number }>(
    `${viewKey}:page`,
    { key: "", page: 0 },
  );

  // [Pagination] Derive the page from the filter key so a new window or filter starts at page 0
  // in the same render, instead of fetching a stale page first and resetting afterwards
  const filterKey = `${observabilityWindowKey(timeWindow)}|${statusFilter}`;
  const page = pageState.key === filterKey ? pageState.page : 0;
  const setPage = useCallback(
    (next: number) => setPageState({ key: filterKey, page: next }),
    [filterKey, setPageState],
  );

  const query = useQuery({
    queryKey: queryKeys.llmCalls(activeWorkspaceId, timeWindow, statusFilter, page),
    queryFn: () =>
      fetchLlmCalls(timeWindow, {
        limit: LLM_CALLS_PAGE_SIZE,
        offset: page * LLM_CALLS_PAGE_SIZE,
        status: statusFilter === "all" ? undefined : statusFilter,
      }),
    enabled: activeWorkspaceId !== null,
    placeholderData: keepPreviousData,
  });

  return {
    items: query.data?.items ?? [],
    total: query.data?.total ?? 0,
    page,
    setPage,
    isLoading: query.isFetching,
    error: query.error
      ? query.error instanceof Error
        ? query.error.message
        : "Failed to load calls."
      : null,
  };
}
