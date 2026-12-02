/**
 * Loads the span waterfall of a single trace on demand, cached by React Query.
 */

import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { fetchTrace } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import { TraceSpanItem } from "@/types/observability";

export interface UseTraceResult {
  spans: TraceSpanItem[];
  isLoading: boolean;
  error: string | null;
}

/**
 * Fetches spans whenever a trace id is provided; returns an idle state when it is null.
 */
export function useTrace(traceId: string | null): UseTraceResult {
  const { activeWorkspaceId } = useAuth();
  const query = useQuery({
    queryKey: queryKeys.trace(activeWorkspaceId, traceId ?? ""),
    queryFn: () => fetchTrace(traceId ?? ""),
    // [Immutability] A finished trace never changes, so it never needs a refetch
    staleTime: Infinity,
    enabled: traceId !== null && activeWorkspaceId !== null,
  });
  return {
    spans: query.data ?? [],
    isLoading: query.isLoading,
    error: query.error
      ? query.error instanceof Error
        ? query.error.message
        : "Failed to load trace."
      : null,
  };
}
