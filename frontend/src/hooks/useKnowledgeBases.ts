/**
 * Knowledge bases of one agent, with create, update, delete and reindex mutations.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import {
  createKnowledgeBase,
  deleteKnowledgeBase,
  fetchKnowledgeBases,
  reindexKnowledgeBase,
  updateKnowledgeBase,
} from "@/lib/knowledgeApi";
import { queryKeys } from "@/lib/queryKeys";
import type {
  KnowledgeBase,
  KnowledgeBaseCreatePayload,
  KnowledgeBaseUpdatePayload,
} from "@/types/knowledge";

const NO_BASES: KnowledgeBase[] = [];

export interface UseKnowledgeBasesResult {
  bases: KnowledgeBase[];
  isLoading: boolean;
  error: string | null;
  createBase: (payload: KnowledgeBaseCreatePayload) => Promise<KnowledgeBase>;
  updateBase: (kbId: string, payload: KnowledgeBaseUpdatePayload) => Promise<KnowledgeBase>;
  deleteBase: (kbId: string) => Promise<void>;
  reindexBase: (kbId: string) => Promise<KnowledgeBase>;
  isCreating: boolean;
}

/**
 * Loads the knowledge bases attached to an agent and exposes their mutations.
 */
export function useKnowledgeBases(agentId: string): UseKnowledgeBasesResult {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const basesKey = queryKeys.knowledgeBases(activeWorkspaceId, agentId);

  const query = useQuery({
    queryKey: basesKey,
    queryFn: () => fetchKnowledgeBases(agentId),
    enabled: activeWorkspaceId !== null && agentId.length > 0,
  });

  const refreshBases = () => queryClient.invalidateQueries({ queryKey: basesKey });
  // [Reindex] Every document goes back to pending, so its document list must refresh too
  const refreshDocuments = (kbId: string) =>
    queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeDocuments(activeWorkspaceId, kbId) });

  const create = useMutation({ mutationFn: createKnowledgeBase, onSuccess: refreshBases });
  const update = useMutation({
    mutationFn: ({ kbId, payload }: { kbId: string; payload: KnowledgeBaseUpdatePayload }) =>
      updateKnowledgeBase(kbId, payload),
    onSuccess: (base) => {
      void refreshBases();
      void refreshDocuments(base.id);
    },
  });
  const remove = useMutation({ mutationFn: deleteKnowledgeBase, onSuccess: refreshBases });
  const reindex = useMutation({
    mutationFn: reindexKnowledgeBase,
    onSuccess: (base) => {
      void refreshBases();
      void refreshDocuments(base.id);
    },
  });

  return {
    bases: query.data ?? NO_BASES,
    isLoading: query.isLoading,
    error: query.error instanceof Error ? query.error.message : null,
    createBase: create.mutateAsync,
    updateBase: (kbId, payload) => update.mutateAsync({ kbId, payload }),
    deleteBase: remove.mutateAsync,
    reindexBase: reindex.mutateAsync,
    isCreating: create.isPending,
  };
}
