/**
 * Resolves a relative range selection (24h, 7d...) into a concrete, refreshable time window.
 */

import { useCallback, useMemo, useState } from "react";
import { ObservabilityRangeId, ObservabilityWindow } from "@/types/observability";

const RANGE_HOURS: Record<ObservabilityRangeId, number> = {
  "24h": 24,
  "7d": 24 * 7,
  "30d": 24 * 30,
  "90d": 24 * 90,
};

export interface UseObservabilityWindowResult {
  rangeId: ObservabilityRangeId;
  setRangeId: (rangeId: ObservabilityRangeId) => void;
  timeWindow: ObservabilityWindow;
  refresh: () => void;
}

/**
 * Keeps the selected range and recomputes the window end on explicit refresh only,
 * so re-renders never shift the window and re-trigger every query.
 */
export function useObservabilityWindow(
  initialRange: ObservabilityRangeId = "7d",
): UseObservabilityWindowResult {
  const [rangeId, setRangeIdState] = useState<ObservabilityRangeId>(initialRange);
  const [anchor, setAnchor] = useState<number>(() => Date.now());

  const setRangeId = useCallback((next: ObservabilityRangeId) => {
    setRangeIdState(next);
    setAnchor(Date.now());
  }, []);

  const refresh = useCallback(() => setAnchor(Date.now()), []);

  const timeWindow = useMemo<ObservabilityWindow>(() => {
    const end = new Date(anchor);
    const start = new Date(anchor - RANGE_HOURS[rangeId] * 60 * 60 * 1000);
    return {
      start: start.toISOString(),
      end: end.toISOString(),
      bucket: rangeId === "24h" ? "hour" : "day",
    };
  }, [anchor, rangeId]);

  return { rangeId, setRangeId, timeWindow, refresh };
}
