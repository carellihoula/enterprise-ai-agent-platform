import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { toast } from "@/components/ui/toast";
import { fetchConversationContext, forgetMemory, resetConversationContext } from "@/lib/conversationApi";
import { queryKeys } from "@/lib/queryKeys";
import type { ContextResetTarget } from "@/types/conversationContext";

/**
 * Loads a conversation's context breakdown and the actions that clear parts of it.
 */
export function useConversationContext(sessionId: string | null) {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const key = queryKeys.sessionContext(activeWorkspaceId, sessionId ?? "none");

  const query = useQuery({
    queryKey: key,
    queryFn: () => fetchConversationContext(sessionId as string),
    enabled: activeWorkspaceId !== null && sessionId !== null,
  });

  const reset = useMutation({
    mutationFn: (target: ContextResetTarget) => resetConversationContext(sessionId as string, target),
    onSuccess: (data) => queryClient.setQueryData(key, data),
    onError: (err) => toast.error(err instanceof Error ? err.message : "Could not reset the context.", "Context"),
  });

  const forget = useMutation({
    mutationFn: forgetMemory,
    onError: (err) => toast.error(err instanceof Error ? err.message : "Could not forget the memory.", "Context"),
  });

  return { context: query.data, isLoading: query.isLoading, reset, forget };
}
