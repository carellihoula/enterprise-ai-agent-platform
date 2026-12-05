/**
 * Documents of one knowledge base, polled while indexing is in progress.
 */

import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import {
  deleteKnowledgeDocument,
  fetchKnowledgeDocuments,
  retryKnowledgeDocument,
  uploadKnowledgeDocument,
} from "@/lib/knowledgeApi";
import { queryKeys } from "@/lib/queryKeys";
import type { KnowledgeDocument, KnowledgeUploadResult } from "@/types/knowledge";

const NO_DOCUMENTS: KnowledgeDocument[] = [];
// [Polling] Indexing runs in the background; refresh statuses until every file settles
const POLL_INTERVAL_MS = 2000;

const isInProgress = (doc: KnowledgeDocument) =>
  doc.status === "pending" || doc.status === "processing";

export interface UseKnowledgeDocumentsResult {
  documents: KnowledgeDocument[];
  isLoading: boolean;
  error: string | null;
  upload: (file: File) => Promise<KnowledgeUploadResult>;
  retry: (documentId: string) => Promise<KnowledgeDocument>;
  remove: (documentId: string) => Promise<void>;
}

/**
 * Loads a knowledge base's documents and exposes upload, retry and delete.
 */
export function useKnowledgeDocuments(kbId: string, agentId: string): UseKnowledgeDocumentsResult {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const documentsKey = queryKeys.knowledgeDocuments(activeWorkspaceId, kbId);

  const query = useQuery({
    queryKey: documentsKey,
    queryFn: () => fetchKnowledgeDocuments(kbId),
    enabled: activeWorkspaceId !== null,
    refetchInterval: (current) =>
      current.state.data?.some(isInProgress) ? POLL_INTERVAL_MS : false,
  });

  const documents = query.data ?? NO_DOCUMENTS;
  const inProgress = documents.some(isInProgress);
  const wasInProgress = useRef(inProgress);

  useEffect(() => {
    // [Counters] Ready/failed totals on the knowledge base change when indexing settles
    if (wasInProgress.current && !inProgress) {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.knowledgeBases(activeWorkspaceId, agentId),
      });
    }
    wasInProgress.current = inProgress;
  }, [inProgress, queryClient, activeWorkspaceId, agentId]);

  const refresh = () => queryClient.invalidateQueries({ queryKey: documentsKey });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadKnowledgeDocument(kbId, file),
    onSuccess: refresh,
  });
  const retryMutation = useMutation({
    mutationFn: (documentId: string) => retryKnowledgeDocument(kbId, documentId),
    onSuccess: refresh,
  });
  const removeMutation = useMutation({
    mutationFn: (documentId: string) => deleteKnowledgeDocument(kbId, documentId),
    onSuccess: (_, documentId) => {
      queryClient.setQueryData<KnowledgeDocument[]>(documentsKey, (rows) =>
        rows?.filter((row) => row.id !== documentId),
      );
      void queryClient.invalidateQueries({
        queryKey: queryKeys.knowledgeBases(activeWorkspaceId, agentId),
      });
    },
  });

  return {
    documents,
    isLoading: query.isLoading,
    error: query.error instanceof Error ? query.error.message : null,
    upload: uploadMutation.mutateAsync,
    retry: retryMutation.mutateAsync,
    remove: removeMutation.mutateAsync,
  };
}
