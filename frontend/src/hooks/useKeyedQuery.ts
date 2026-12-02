/**
 * Minimal keyed async query hook: loading state is derived from the key instead of being
 * toggled synchronously inside effects, which avoids cascading renders.
 */

import { useEffect, useRef, useState } from "react";

interface KeyedResult<T> {
  key: string;
  data: T | null;
  error: string | null;
}

export interface UseKeyedQueryResult<T> {
  data: T | null;
  isLoading: boolean;
  error: string | null;
}

/**
 * Runs `fetcher` whenever `key` changes and keeps the last successful data while the
 * next key loads, so tables and charts do not flash empty on every filter change.
 *
 * @param key - Stable identifier of the query inputs; `null` disables the query.
 * @param fetcher - Function performing the request for the current key.
 * @param errorFallback - Message used when the thrown value is not an `Error`.
 */
export function useKeyedQuery<T>(
  key: string | null,
  fetcher: () => Promise<T>,
  errorFallback: string,
): UseKeyedQueryResult<T> {
  const [result, setResult] = useState<KeyedResult<T> | null>(null);
  const [lastData, setLastData] = useState<T | null>(null);
  // [Stability] Keep the latest fetcher without making it an effect dependency
  const fetcherRef = useRef(fetcher);
  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  useEffect(() => {
    if (key === null) return;
    let active = true;
    fetcherRef
      .current()
      .then((data) => {
        if (!active) return;
        setResult({ key, data, error: null });
        setLastData(data);
      })
      .catch((err: unknown) => {
        if (active) {
          setResult({
            key,
            data: null,
            error: err instanceof Error ? err.message : errorFallback,
          });
        }
      });
    return () => {
      active = false;
    };
  }, [key, errorFallback]);

  if (key === null) return { data: null, isLoading: false, error: null };
  const isCurrent = result?.key === key;
  return {
    data: isCurrent ? result.data : lastData,
    isLoading: !isCurrent,
    error: isCurrent ? result.error : null,
  };
}
