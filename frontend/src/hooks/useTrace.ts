/**
 * Loads the span waterfall of a single trace on demand.
 */

import { useCallback } from "react";
import { fetchTrace } from "@/lib/api";
import { TraceSpanItem } from "@/types/observability";
import { useKeyedQuery } from "./useKeyedQuery";

export interface UseTraceResult {
  spans: TraceSpanItem[];
  isLoading: boolean;
  error: string | null;
}

/**
 * Fetches spans whenever a trace id is provided; returns an idle state when it is null.
 */
export function useTrace(traceId: string | null): UseTraceResult {
  const fetchSpans = useCallback(() => fetchTrace(traceId ?? ""), [traceId]);
  const query = useKeyedQuery(traceId, fetchSpans, "Failed to load trace.");
  return {
    // [Staleness] Never show a previous trace's spans while another one loads
    spans: query.isLoading ? [] : (query.data ?? []),
    isLoading: query.isLoading,
    error: query.error,
  };
}
