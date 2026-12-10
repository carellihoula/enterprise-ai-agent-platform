/**
 * Lets an agent's editors chat with its unpublished draft in the playground, while every
 * other user keeps getting the live version.
 */

import { useState } from "react";
import { useAuth } from "@/contexts/AuthContext";
import type { Agent } from "@/types/agent";

export function useDraftTesting(activeAgent: Agent | null) {
  const { user, activeRole, hasPermission } = useAuth();
  // [Per Agent] The choice is tied to one agent, so switching agents goes back to live
  const [draftAgentId, setDraftAgentId] = useState<string | null>(null);

  const isEditor =
    hasPermission("agents:write") &&
    (activeRole === "owner" || activeRole === "admin" || activeAgent?.created_by === user?.id);
  // [Published Only] An unpublished agent already runs its draft for everyone
  const canTestDraft = Boolean(activeAgent?.active_version_id) && isEditor;
  const testDraft = canTestDraft && draftAgentId === activeAgent?.id;

  return {
    canTestDraft,
    testDraft,
    setTestDraft: (enabled: boolean) => setDraftAgentId(enabled && activeAgent ? activeAgent.id : null),
  };
}
