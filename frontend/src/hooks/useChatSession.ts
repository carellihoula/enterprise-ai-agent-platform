import { useState, useEffect, useRef, useCallback } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { queryKeys } from "@/lib/queryKeys";
import { Message, Session, ModelConfigState, PendingApproval, ChatAttachment } from "@/types/chat";
import {
  fetchSessions,
  createSession,
  fetchSessionDetails,
  deleteSession,
  fetchActiveRunId,
  resolveToolApproval,
  uploadChatAttachment,
  deleteChatAttachment,
} from "@/lib/api";
import { toast } from "@/components/ui/toast";
import { rewindSession } from "@/lib/conversationApi";
import { useRunStream } from "@/hooks/useRunStream";

interface UseChatSessionOptions {
  modelConfig: ModelConfigState;
  activeAssistantId?: string;
  onSessionSelected?: () => void;
  onAssistantMatched?: (assistantId: string) => void;
}

/**
 * Custom hook encapsulating conversation session lifecycle, message streaming,
 * abort handling, and API integration.
 */
const NO_SESSIONS: Session[] = [];

/**
 * Converts persisted session messages into UI messages (trace steps become tool calls).
 */
function hydrateMessages(detail: Session): Message[] {
  return (detail.messages || []).map((m) => ({
    ...m,
    toolCalls: m.toolCalls ?? m.trace_steps,
  }));
}

export function useChatSession({
  modelConfig,
  activeAssistantId,
  onSessionSelected,
  onAssistantMatched,
}: UseChatSessionOptions) {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  // [Cache] The conversation list is cached per workspace and refreshed in the background
  const sessionsQuery = useQuery({
    queryKey: queryKeys.sessions(activeWorkspaceId),
    queryFn: fetchSessions,
    enabled: activeWorkspaceId !== null,
  });
  const sessions = sessionsQuery.data ?? NO_SESSIONS;
  const isLoadingSessions = sessionsQuery.isLoading;
  const setSessions = (update: (prev: Session[]) => Session[]) =>
    queryClient.setQueryData<Session[]>(queryKeys.sessions(activeWorkspaceId), (prev) =>
      update(prev ?? []),
    );
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  // [Race Guard] Ignore a slow response for a conversation the user already left
  const currentSessionIdRef = useRef<string | null>(null);
  useEffect(() => {
    currentSessionIdRef.current = currentSessionId;
  }, [currentSessionId]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoadingMessages, setIsLoadingMessages] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [pendingApproval, setPendingApproval] = useState<PendingApproval | null>(null);
  const [isResolvingApproval, setIsResolvingApproval] = useState(false);
  const [pendingAttachments, setPendingAttachments] = useState<ChatAttachment[]>([]);
  const [isUploadingAttachment, setIsUploadingAttachment] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const isMountedRef = useRef(false);
  // [Cache Sync] Raised when a turn ends, so the sync effect stores its final messages
  const turnPendingSyncRef = useRef(false);
  const retryRef = useRef<() => void>(() => undefined);
  const runStream = useRunStream({
    setMessages,
    setPendingApproval,
    setIsStreaming,
    onTurnEnded: () => {
      turnPendingSyncRef.current = true;
      // [Titles] The server may rename a conversation after its first turn
      void queryClient.invalidateQueries({
        queryKey: queryKeys.sessions(activeWorkspaceId),
        exact: true,
      });
      // [Context Panel] Each turn records a new breakdown of what it sent
      if (currentSessionIdRef.current) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.sessionContext(activeWorkspaceId, currentSessionIdRef.current),
        });
      }
    },
    onRetry: () => retryRef.current(),
  });

  // [Security] Early versions stored provider keys in the browser; a stale one would override
  // the workspace configuration, so they are removed
  useEffect(() => {
    try {
      Object.keys(window.localStorage)
        .filter((key) => /^(api_key|base_url)_/.test(key))
        .forEach((key) => window.localStorage.removeItem(key));
    } catch {
      // Storage unavailable (private mode): nothing to clean
    }
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!sessionsQuery.error) return;
    toast.error(
      "Could not connect to the backend server. Please verify the service is running.",
      "Connection Error",
    );
  }, [sessionsQuery.error]);

  const handleSelectSession = async (sessionId: string) => {
    if (!isMountedRef.current) return;
    // [Durable Runs] Leaving a conversation never stops its run; reopening it reattaches
    if (currentSessionIdRef.current !== sessionId && runStream.isActive()) runStream.detach();
    setCurrentSessionId(sessionId);
    currentSessionIdRef.current = sessionId;
    onSessionSelected?.();
    setErrorMessage(null);
    const detailKey = queryKeys.sessionDetail(activeWorkspaceId, sessionId);
    // [One Agent] Reopening a conversation brings back the agent it belongs to, at once
    const listed = sessions.find((s) => s.id === sessionId);
    const listedAgentId = listed?.agent_id ?? listed?.assistant_id;
    if (listedAgentId) onAssistantMatched?.(listedAgentId);

    // [Instant Switch] A conversation opened before renders from the cache right away
    const cached = queryClient.getQueryData<Session>(detailKey);
    if (cached) {
      setMessages(hydrateMessages(cached));
      setIsLoadingMessages(false);
    } else {
      setIsLoadingMessages(true);
    }

    try {
      // [Freshness] Served from the cache when fresh, otherwise refetched in the background
      const detail = await queryClient.fetchQuery({
        queryKey: detailKey,
        queryFn: () => fetchSessionDetails(sessionId),
      });
      if (!isMountedRef.current || currentSessionIdRef.current !== sessionId) return;
      // [Streaming Safety] Never replace messages that are being streamed into
      if (runStream.isActive()) return;
      setMessages(hydrateMessages(detail));
      // [Sync] Update selected assistant if session was bound to an assistant
      const detailAgentId = detail.agent_id ?? detail.assistant_id;
      if (detailAgentId && detailAgentId !== listedAgentId) onAssistantMatched?.(detailAgentId);
      // [Durable Runs] A turn still running (e.g. after a reload) is shown again live
      const runId = await fetchActiveRunId(sessionId);
      if (runId && currentSessionIdRef.current === sessionId && !runStream.isActive()) {
        void runStream.reattach(runId);
      }
    } catch {
      if (!isMountedRef.current || currentSessionIdRef.current !== sessionId) return;
      toast.error("Failed to load conversation messages.", "Session Error");
    } finally {
      if (isMountedRef.current && currentSessionIdRef.current === sessionId) {
        setIsLoadingMessages(false);
      }
    }
  };

  // [Initial Selection] Open the most recent conversation once the list first loads
  const autoSelectedRef = useRef(false);
  useEffect(() => {
    if (autoSelectedRef.current || !sessionsQuery.data) return;
    autoSelectedRef.current = true;
    if (sessionsQuery.data.length > 0 && !currentSessionIdRef.current) {
      void handleSelectSession(sessionsQuery.data[0].id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionsQuery.data]);

  // [Cache Sync] After each finished turn, store the local messages as the conversation's
  // cached state and mark it stale, so a later visit is instant and then reconciled with
  // the server copy (persisted ids, attachments, trace steps). Merely opening a
  // conversation must not mark it stale, or every switch would refetch.
  useEffect(() => {
    if (isStreaming || !currentSessionId || !turnPendingSyncRef.current) return;
    turnPendingSyncRef.current = false;
    const detailKey = queryKeys.sessionDetail(activeWorkspaceId, currentSessionId);
    const base =
      queryClient.getQueryData<Session>(detailKey) ??
      sessions.find((s) => s.id === currentSessionId);
    if (!base) return;
    queryClient.setQueryData<Session>(detailKey, { ...base, messages });
    void queryClient.invalidateQueries({ queryKey: detailKey, refetchType: "none" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isStreaming, messages, currentSessionId]);

  const handleNewSession = async (_customTitle?: string, _assistantIdOverride?: string) => {
    if (runStream.isActive()) runStream.detach();
    setErrorMessage(null);
    // [Lazy Persistence] Reset local draft state; DB session is created only when the user sends a message
    setCurrentSessionId(null);
    setMessages([]);
    onSessionSelected?.();
  };

  const handleDeleteSession = async (
    sessionId: string,
    e: React.MouseEvent,
  ) => {
    e.stopPropagation();
    try {
      await deleteSession(sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      queryClient.removeQueries({
        queryKey: queryKeys.sessionDetail(activeWorkspaceId, sessionId),
      });
      if (currentSessionId === sessionId) {
        setCurrentSessionId(null);
        setMessages([]);
      }
    } catch (err: any) {
      toast.error(
        "Failed to delete conversation session.",
        "Delete Error",
      );
    }
  };

  const handleStopStreaming = () => {
    if (runStream.isActive()) runStream.stop();
  };

  /**
   * Sends a question. `attachmentsOverride` replaces the composer's pending files, for a
   * question sent again with the files it had.
   */
  const handleSendMessage = async (content: string, attachmentsOverride?: ChatAttachment[]) => {
    let activeSessionId = currentSessionId;

    if (!activeSessionId) {
      try {
        const newSession = await createSession(content.slice(0, 30), activeAssistantId);
        setSessions((prev) => [newSession, ...prev]);
        activeSessionId = newSession.id;
        setCurrentSessionId(newSession.id);
      } catch (err: any) {
        toast.error("Failed to initialize conversation session.", "Session Error");
        return;
      }
    }

    const attachmentsToSend = attachmentsOverride ?? [...pendingAttachments];
    if (!attachmentsOverride) setPendingAttachments([]);
    const userMessage: Message = {
      role: "user",
      content,
      attachments: attachmentsToSend.length > 0 ? attachmentsToSend : undefined,
    };
    setMessages((prev) => [...prev, userMessage]);
    setIsStreaming(true);
    setErrorMessage(null);

    const assistantMessage: Message = { role: "assistant", content: "" };
    setMessages((prev) => [...prev, assistantMessage]);

    // [Credentials] Keys come from the agent or the workspace provider configuration on the
    // server; the browser never sends one
    const prov = modelConfig.providerId.toLowerCase();
    const baseUrl =
      prov === "custom" || prov === "openrouter" ? modelConfig.baseUrl || undefined : undefined;

    await runStream.send({
      sessionId: activeSessionId,
      assistantId: activeAssistantId,
      messages: [userMessage],
      providerName: modelConfig.providerId,
      modelName: modelConfig.modelName,
      temperature: modelConfig.temperature,
      maxTokens: modelConfig.maxTokens,
      enableReasoning: modelConfig.enableReasoning,
      reasoningEffort: modelConfig.reasoningEffort,
      systemInstruction: modelConfig.systemPrompt,
      baseUrl,
      attachmentIds: attachmentsToSend.map((a) => a.id),
    });
  };

  /**
   * Drops the conversation from the question at `index` onwards, then sends `content` in its
   * place: the answer that follows replaces everything that came after it.
   */
  const resendFrom = async (index: number, content: string) => {
    if (runStream.isActive() || messages[index]?.role !== "user") return;
    let attachments = messages[index].attachments ?? [];
    if (currentSessionId) {
      try {
        // [Persistence] The server keeps the turns too; local and server lists share positions
        attachments = await rewindSession(currentSessionId, index);
        if (attachments.length === 0) attachments = messages[index].attachments ?? [];
      } catch (err) {
        toast.error(err instanceof Error ? err.message : "Could not update the conversation.", "Chat Error");
        return;
      }
    }
    setMessages((prev) => prev.slice(0, index));
    await handleSendMessage(content, attachments);
  };

  const handleRetryLastMessage = () => {
    const index = messages.map((m) => m.role).lastIndexOf("user");
    if (index >= 0) void resendFrom(index, messages[index].content);
  };

  // [Stable Callbacks] Memoized messages keep their first callbacks, so these delegate to the
  // latest implementation instead of capturing a stale conversation
  const latestRef = useRef({ retry: handleRetryLastMessage, resendFrom });
  useEffect(() => {
    retryRef.current = handleRetryLastMessage;
    latestRef.current = { retry: handleRetryLastMessage, resendFrom };
  });
  const handleRegenerate = useCallback(() => latestRef.current.retry(), []);
  const handleEditMessage = useCallback(
    (index: number, content: string) => void latestRef.current.resendFrom(index, content),
    [],
  );

  const handleApprovalDecision = async (decision: "approve" | "reject") => {
    if (!pendingApproval || isResolvingApproval) return;
    setIsResolvingApproval(true);
    try {
      await resolveToolApproval(pendingApproval.approvalId, decision);
      setPendingApproval(null);
    } catch (err: any) {
      toast.add({
        variant: "destructive",
        title: "Approval Error",
        description: err?.message || "Failed to submit tool approval decision.",
      });
    } finally {
      setIsResolvingApproval(false);
    }
  };

  const handleAttachFiles = async (files: FileList | File[]) => {
    const fileArray = Array.from(files);
    if (fileArray.length === 0) return;

    const remainingSlots = 5 - pendingAttachments.length;
    if (remainingSlots <= 0) {
      toast.add({
        variant: "destructive",
        title: "Attachment Limit",
        description: "Maximum 5 attachments allowed per message.",
      });
      return;
    }

    setIsUploadingAttachment(true);
    try {
      const uploaded: ChatAttachment[] = [];
      for (const file of fileArray.slice(0, remainingSlots)) {
        const item = await uploadChatAttachment(file, currentSessionId ?? undefined);
        uploaded.push(item);
      }
      setPendingAttachments((prev) => [...prev, ...uploaded]);
    } catch (err: any) {
      toast.add({
        variant: "destructive",
        title: "Upload Error",
        description: err?.message || "Failed to upload attachment.",
      });
    } finally {
      setIsUploadingAttachment(false);
    }
  };

  const handleRemoveAttachment = async (attachmentId: string) => {
    setPendingAttachments((prev) => prev.filter((a) => a.id !== attachmentId));
    try {
      await deleteChatAttachment(attachmentId);
    } catch {
      // Ignore cleanup failures for removed drafts
    }
  };

  return {
    sessions,
    currentSessionId,
    messages,
    isLoadingSessions,
    isLoadingMessages,
    isStreaming,
    pendingApproval,
    isResolvingApproval,
    pendingAttachments,
    isUploadingAttachment,
    errorMessage,
    setErrorMessage,
    handleSelectSession,
    handleNewSession,
    handleDeleteSession,
    handleSendMessage,
    handleStopStreaming,
    handleRetryLastMessage: handleRegenerate,
    handleEditMessage,
    handleApprovalDecision,
    handleAttachFiles,
    handleRemoveAttachment,
  };
}
