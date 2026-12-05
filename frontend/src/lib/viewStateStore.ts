/**
 * In-memory store for per-page UI state (filters, selected range, pagination) that must
 * survive navigating away from a page and back, without persisting across reloads.
 *
 * Pages are unmounted when the user switches tabs; keeping their filters here means the
 * React Query keys stay identical on return, so the cached data is shown immediately.
 */

import { useCallback, useSyncExternalStore } from "react";

const values = new Map<string, unknown>();
const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/**
 * Drops every stored view state, e.g. on logout so filters never leak between users.
 */
export function clearViewState(): void {
  values.clear();
  emit();
}

/**
 * `useState`-like hook whose value outlives the component.
 *
 * @param key - Unique key; include the workspace id when the value holds workspace data.
 * @param initial - Value used until the key is first written.
 * @returns The current value and a setter accepting a value or an updater function.
 */
export function useViewState<T>(
  key: string,
  initial: T | (() => T),
): [T, (next: T | ((prev: T) => T)) => void] {
  if (!values.has(key)) {
    // [Init] Seeding during render is safe: it only happens once per key and never notifies
    values.set(key, typeof initial === "function" ? (initial as () => T)() : initial);
  }
  const value = useSyncExternalStore(
    subscribe,
    () => values.get(key) as T,
    () => values.get(key) as T,
  );
  const setValue = useCallback(
    (next: T | ((prev: T) => T)) => {
      const prev = values.get(key) as T;
      const resolved = typeof next === "function" ? (next as (p: T) => T)(prev) : next;
      if (Object.is(resolved, prev)) return;
      values.set(key, resolved);
      emit();
    },
    [key],
  );
  return [value, setValue];
}
