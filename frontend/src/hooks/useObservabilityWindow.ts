/**
 * Resolves a relative range selection (24h, 7d...) into a concrete, refreshable time window
 * that survives navigating away from the page and back.
 */

import { useCallback, useEffect, useMemo } from "react";
import { useViewState } from "@/lib/viewStateStore";
import { ObservabilityRangeId, ObservabilityWindow } from "@/types/observability";

const RANGE_HOURS: Record<ObservabilityRangeId, number> = {
  "24h": 24,
  "7d": 24 * 7,
  "30d": 24 * 30,
  "90d": 24 * 90,
};

// [Freshness] Past this age, a revisited page slides its window to "now" in the background
const AUTO_ADVANCE_AFTER_MS = 60_000;

export interface UseObservabilityWindowResult {
  rangeId: ObservabilityRangeId;
  setRangeId: (rangeId: ObservabilityRangeId) => void;
  timeWindow: ObservabilityWindow;
  refresh: () => void;
}

/**
 * Keeps the selected range and the window end in the view-state store, so returning to the
 * page reuses the same query keys (instant cached render). A window older than one minute
 * is advanced on return; cached data stays visible while the newer window loads.
 *
 * @param viewKey - Unique key of the page using the window (e.g. "usage:<workspaceId>").
 * @param initialRange - Range used the first time the page opens.
 */
export function useObservabilityWindow(
  viewKey: string,
  initialRange: ObservabilityRangeId = "7d",
): UseObservabilityWindowResult {
  const [rangeId, setRangeIdState] = useViewState<ObservabilityRangeId>(
    `${viewKey}:range`,
    initialRange,
  );
  const [anchor, setAnchor] = useViewState<number>(`${viewKey}:anchor`, () => Date.now());

  useEffect(() => {
    if (Date.now() - anchor > AUTO_ADVANCE_AFTER_MS) setAnchor(Date.now());
    // [Mount Only] Advance once when the page is revisited, not on every anchor change
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const setRangeId = useCallback(
    (next: ObservabilityRangeId) => {
      setRangeIdState(next);
      setAnchor(Date.now());
    },
    [setRangeIdState, setAnchor],
  );

  const refresh = useCallback(() => setAnchor(Date.now()), [setAnchor]);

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
