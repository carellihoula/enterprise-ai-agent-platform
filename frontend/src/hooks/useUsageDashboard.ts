/**
 * Loads the usage dashboard data (summary, timeseries, breakdown) for a time window,
 * cached by React Query so revisiting the page renders instantly.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import {
  fetchObservabilityBreakdown,
  fetchObservabilitySummary,
  fetchObservabilityTimeseries,
} from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import {
  BreakdownDimension,
  BreakdownRow,
  ObservabilitySummary,
  ObservabilityWindow,
  TimeseriesPoint,
} from "@/types/observability";

export interface UseUsageDashboardResult {
  summary: ObservabilitySummary | null;
  timeseries: TimeseriesPoint[];
  breakdown: BreakdownRow[];
  isLoading: boolean;
  isBreakdownLoading: boolean;
  error: string | null;
}

function errorMessage(error: unknown): string | null {
  return error ? (error instanceof Error ? error.message : "Failed to load usage data.") : null;
}

/**
 * Fetches summary, timeseries, and breakdown as independent cached queries; switching the
 * breakdown dimension only refetches the breakdown.
 */
export function useUsageDashboard(
  timeWindow: ObservabilityWindow,
  dimension: BreakdownDimension,
): UseUsageDashboardResult {
  const { activeWorkspaceId } = useAuth();
  // [UX] Keep showing the previous figures while a new window or scope loads
  const common = { enabled: activeWorkspaceId !== null, placeholderData: keepPreviousData };

  const summary = useQuery({
    queryKey: queryKeys.usageSummary(activeWorkspaceId, timeWindow),
    queryFn: () => fetchObservabilitySummary(timeWindow),
    ...common,
  });
  const timeseries = useQuery({
    queryKey: queryKeys.usageTimeseries(activeWorkspaceId, timeWindow),
    queryFn: () => fetchObservabilityTimeseries(timeWindow),
    ...common,
  });
  const breakdown = useQuery({
    queryKey: queryKeys.usageBreakdown(activeWorkspaceId, timeWindow, dimension),
    queryFn: () => fetchObservabilityBreakdown(timeWindow, dimension),
    ...common,
  });

  return {
    summary: summary.data ?? null,
    timeseries: timeseries.data ?? [],
    breakdown: breakdown.data ?? [],
    isLoading: summary.isFetching || timeseries.isFetching,
    isBreakdownLoading: breakdown.isFetching,
    error: errorMessage(summary.error ?? timeseries.error ?? breakdown.error),
  };
}
