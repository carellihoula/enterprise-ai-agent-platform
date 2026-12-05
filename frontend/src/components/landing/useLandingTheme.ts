/**
 * Light / dark theme of the public landing page.
 *
 * The choice is read synchronously on first render (no flash of the wrong theme), defaults
 * to the operating system preference, and is remembered in localStorage.
 */

import { useCallback, useSyncExternalStore } from "react";

export type LandingTheme = "light" | "dark";

const STORAGE_KEY = "landing_theme";
const listeners = new Set<() => void>();
let current: LandingTheme | null = null;

function readInitialTheme(): LandingTheme {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // [Restricted Storage] Fall through to the system preference
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function getSnapshot(): LandingTheme {
  if (current === null) current = readInitialTheme();
  return current;
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/**
 * Returns the landing theme and a toggle that persists the visitor's choice.
 */
export function useLandingTheme(): [LandingTheme, () => void] {
  const theme = useSyncExternalStore(subscribe, getSnapshot, () => "light" as LandingTheme);
  const toggle = useCallback(() => {
    current = getSnapshot() === "dark" ? "light" : "dark";
    try {
      window.localStorage.setItem(STORAGE_KEY, current);
    } catch {
      // [Restricted Storage] The choice still applies for this visit
    }
    listeners.forEach((listener) => listener());
  }, []);
  return [theme, toggle];
}
