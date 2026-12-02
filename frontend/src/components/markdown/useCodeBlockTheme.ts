/**
 * Shared code block theme (dark / light) read synchronously from localStorage.
 *
 * Reading the saved theme in a mount effect made every new code block paint dark first and
 * then flip to light. A module-level store read during render gives each block the right
 * theme on its very first paint, and keeps all blocks (and browser tabs) in sync.
 */

import { useCallback, useSyncExternalStore } from "react";

export type CodeBlockTheme = "dark" | "light";

const STORAGE_KEY = "code_block_theme";
const DEFAULT_THEME: CodeBlockTheme = "dark";

let current: CodeBlockTheme | null = null;
const listeners = new Set<() => void>();

function readStoredTheme(): CodeBlockTheme {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    return saved === "light" || saved === "dark" ? saved : DEFAULT_THEME;
  } catch {
    // [Restricted Storage] Private mode or blocked storage falls back to the default theme
    return DEFAULT_THEME;
  }
}

function getSnapshot(): CodeBlockTheme {
  // [Lazy Init] Read storage once, on the first client render that needs it
  if (current === null) current = readStoredTheme();
  return current;
}

function getServerSnapshot(): CodeBlockTheme {
  return DEFAULT_THEME;
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  // [Cross-Tab] Follow a theme change made in another tab
  const onStorage = (event: StorageEvent) => {
    if (event.key !== STORAGE_KEY) return;
    current = readStoredTheme();
    listener();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

/**
 * Returns the shared code block theme and a setter that persists and broadcasts it.
 */
export function useCodeBlockTheme(): [CodeBlockTheme, (theme: CodeBlockTheme) => void] {
  const theme = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  const setTheme = useCallback((next: CodeBlockTheme) => {
    current = next;
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // [Restricted Storage] The choice still applies for this session
    }
    listeners.forEach((listener) => listener());
  }, []);
  return [theme, setTheme];
}
