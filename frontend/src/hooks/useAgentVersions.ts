/**
 * Agent versioning state: history, publish, rollback, restore and draft discard.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { queryKeys } from "@/lib/queryKeys";
import {
  activateAgentVersion,
  discardAgentDraft,
  fetchAgentVersion,
  fetchAgentVersions,
  publishAgentVersion,
  restoreAgentVersion,
} from "@/lib/versionsApi";
import { DRAFT_REF } from "@/types/version";

interface UseAgentVersionsOptions {
  /** Called after any change, so agent lists can refresh their publication badges. */
  onAgentChanged?: (agentId: string) => void | Promise<void>;
  /** Called after the draft was replaced on the server (restore or discard). */
  onDraftReplaced?: (agentId: string) => void | Promise<void>;
}

/**
 * Loads the version history of an agent and exposes its versioning operations. Every
 * operation refreshes the history and the cached version details, including the draft.
 */
export function useAgentVersions(agentId: string | null, options: UseAgentVersionsOptions = {}) {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const listKey = queryKeys.agentVersions(activeWorkspaceId, agentId ?? "none");

  const query = useQuery({
    queryKey: listKey,
    queryFn: () => fetchAgentVersions(agentId as string),
    enabled: activeWorkspaceId !== null && agentId !== null,
  });

  const afterChange = async (draftReplaced: boolean) => {
    if (!agentId) return;
    // [Prefix Match] The list key prefixes every detail key, the draft included
    await queryClient.invalidateQueries({ queryKey: listKey });
    if (draftReplaced) await options.onDraftReplaced?.(agentId);
    await options.onAgentChanged?.(agentId);
  };

  const publish = useMutation({
    mutationFn: (note: string | null) => publishAgentVersion(agentId as string, note),
    onSuccess: () => afterChange(false),
  });
  const activate = useMutation({
    mutationFn: (versionId: string) => activateAgentVersion(agentId as string, versionId),
    onSuccess: () => afterChange(false),
  });
  const restore = useMutation({
    mutationFn: (versionId: string) => restoreAgentVersion(agentId as string, versionId),
    onSuccess: () => afterChange(true),
  });
  const discard = useMutation({
    mutationFn: () => discardAgentDraft(agentId as string),
    onSuccess: () => afterChange(true),
  });

  return {
    data: query.data,
    isLoading: query.isLoading,
    error: query.error,
    publish: publish.mutateAsync,
    activate: activate.mutateAsync,
    restore: restore.mutateAsync,
    discard: discard.mutateAsync,
    isBusy: publish.isPending || activate.isPending || restore.isPending || discard.isPending,
  };
}

/**
 * Loads the full configuration of a version, or of the draft with `ref = "draft"`.
 */
export function useAgentVersionDetail(agentId: string, ref: string | null) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.agentVersion(activeWorkspaceId, agentId, ref ?? DRAFT_REF),
    queryFn: () => fetchAgentVersion(agentId, ref ?? DRAFT_REF),
    enabled: activeWorkspaceId !== null && ref !== null,
  });
}

/**
 * Publishes an agent's saved draft, then refreshes its history and badges. Used by the
 * editor's "Save & publish", which saves the form first.
 */
export function usePublishAgent(onAgentChanged?: (agentId: string) => void | Promise<void>) {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  return async (agentId: string, note: string | null) => {
    await publishAgentVersion(agentId, note);
    await queryClient.invalidateQueries({
      queryKey: queryKeys.agentVersions(activeWorkspaceId, agentId),
    });
    await onAgentChanged?.(agentId);
  };
}
