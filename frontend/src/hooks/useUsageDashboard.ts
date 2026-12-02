/**
 * Loads the usage dashboard data (summary, timeseries, breakdown) for a time window.
 */

import { useCallback } from "react";
import {
  fetchObservabilityBreakdown,
  fetchObservabilitySummary,
  fetchObservabilityTimeseries,
} from "@/lib/api";
import {
  BreakdownDimension,
  BreakdownRow,
  ObservabilitySummary,
  ObservabilityWindow,
  observabilityWindowKey,
  TimeseriesPoint,
} from "@/types/observability";
import { useKeyedQuery } from "./useKeyedQuery";

export interface UseUsageDashboardResult {
  summary: ObservabilitySummary | null;
  timeseries: TimeseriesPoint[];
  breakdown: BreakdownRow[];
  isLoading: boolean;
  isBreakdownLoading: boolean;
  error: string | null;
}

/**
 * Fetches summary and timeseries together, and the breakdown separately so switching
 * the breakdown dimension does not reload the whole dashboard.
 */
export function useUsageDashboard(
  timeWindow: ObservabilityWindow,
  dimension: BreakdownDimension,
): UseUsageDashboardResult {
  const windowKey = observabilityWindowKey(timeWindow);

  const fetchMain = useCallback(
    () =>
      Promise.all([
        fetchObservabilitySummary(timeWindow),
        fetchObservabilityTimeseries(timeWindow),
      ]),
    [timeWindow],
  );
  const main = useKeyedQuery(windowKey, fetchMain, "Failed to load usage data.");

  const fetchBreakdown = useCallback(
    () => fetchObservabilityBreakdown(timeWindow, dimension),
    [timeWindow, dimension],
  );
  const breakdown = useKeyedQuery(
    `${windowKey}|${dimension}`,
    fetchBreakdown,
    "Failed to load breakdown.",
  );

  return {
    summary: main.data?.[0] ?? null,
    timeseries: main.data?.[1] ?? [],
    breakdown: breakdown.data ?? [],
    isLoading: main.isLoading,
    isBreakdownLoading: breakdown.isLoading,
    error: main.error ?? breakdown.error,
  };
}
