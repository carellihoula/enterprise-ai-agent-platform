/**
 * Which evaluation screen is open, kept across navigation so returning lands on it again.
 */

import { useAuth } from "@/contexts/AuthContext";
import { useViewState } from "@/lib/viewStateStore";
import type { EvalScreen } from "./types";

/** Returns the open evaluation screen of the active workspace and its setter. */
export function useEvalScreen() {
  const { activeWorkspaceId } = useAuth();
  return useViewState<EvalScreen>(`evals:${activeWorkspaceId ?? "none"}:screen`, { screen: "list" });
}
