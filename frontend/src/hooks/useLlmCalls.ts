/**
 * Paginated loading of individual LLM calls with an optional status filter.
 */

import { useCallback, useState } from "react";
import { fetchLlmCalls } from "@/lib/api";
import { LlmCallItem, ObservabilityWindow, observabilityWindowKey } from "@/types/observability";
import { useKeyedQuery } from "./useKeyedQuery";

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
 */
export function useLlmCalls(
  timeWindow: ObservabilityWindow,
  statusFilter: CallStatusFilter,
): UseLlmCallsResult {
  const [pageState, setPageState] = useState<{ key: string; page: number }>({ key: "", page: 0 });

  // [Pagination] Derive the page from the filter key so a new window or filter starts at page 0
  // in the same render, instead of fetching a stale page first and resetting afterwards
  const filterKey = `${observabilityWindowKey(timeWindow)}|${statusFilter}`;
  const page = pageState.key === filterKey ? pageState.page : 0;
  const setPage = useCallback(
    (next: number) => setPageState({ key: filterKey, page: next }),
    [filterKey],
  );

  const fetchPage = useCallback(
    () =>
      fetchLlmCalls(timeWindow, {
        limit: LLM_CALLS_PAGE_SIZE,
        offset: page * LLM_CALLS_PAGE_SIZE,
        status: statusFilter === "all" ? undefined : statusFilter,
      }),
    [timeWindow, statusFilter, page],
  );
  const query = useKeyedQuery(`${filterKey}|${page}`, fetchPage, "Failed to load calls.");

  return {
    items: query.data?.items ?? [],
    total: query.data?.total ?? 0,
    page,
    setPage,
    isLoading: query.isLoading,
    error: query.error,
  };
}
