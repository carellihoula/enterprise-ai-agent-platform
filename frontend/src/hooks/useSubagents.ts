/**
 * Workspace sub-agents: agents that only run tasks delegated by chat agents.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { createAgentApi, deleteAgentApi, fetchSubagents, updateAgentApi } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import type { Agent, AgentCreatePayload, AgentUpdatePayload } from "@/types/agent";

const NO_SUBAGENTS: Agent[] = [];

/**
 * Loads the sub-agents of the active workspace and exposes their mutations. Every mutation
 * writes the server result into the cache, so the Sub-agents page and the agent
 * configuration picker stay in sync.
 */
export function useSubagents() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const key = queryKeys.subagents(activeWorkspaceId);

  const query = useQuery({
    queryKey: key,
    queryFn: fetchSubagents,
    enabled: activeWorkspaceId !== null,
  });

  const setList = (update: (list: Agent[]) => Agent[]) =>
    queryClient.setQueryData<Agent[]>(key, (prev) => update(prev ?? []));

  const createMutation = useMutation({
    mutationFn: (payload: AgentCreatePayload) => createAgentApi({ ...payload, kind: "subagent" }),
    onSuccess: (created) =>
      setList((list) => [...list, created].sort((a, b) => a.name.localeCompare(b.name))),
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: AgentUpdatePayload }) =>
      updateAgentApi(id, payload),
    onSuccess: (updated) =>
      setList((list) => list.map((item) => (item.id === updated.id ? updated : item))),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteAgentApi(id),
    // [Stale Links] Agents keep the deleted id until saved; pickers ignore unknown ids
    onSuccess: (_, id) => setList((list) => list.filter((item) => item.id !== id)),
  });

  return {
    subagents: query.data ?? NO_SUBAGENTS,
    isLoading: query.isLoading,
    createSubagent: createMutation.mutateAsync,
    updateSubagent: (id: string, payload: AgentUpdatePayload) =>
      updateMutation.mutateAsync({ id, payload }),
    deleteSubagent: deleteMutation.mutateAsync,
    /** Reloads the list, e.g. after a sub-agent version was published or restored. */
    refreshSubagents: () => queryClient.invalidateQueries({ queryKey: key }),
  };
}
