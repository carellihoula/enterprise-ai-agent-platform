import { useState, useEffect, useRef } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { queryKeys } from "@/lib/queryKeys";
import { Message, Session, ModelConfigState, PendingApproval, ChatAttachment } from "@/types/chat";
import {
  fetchSessions,
  createSession,
  fetchSessionDetails,
  deleteSession,
  streamChatCompletion,
  resolveToolApproval,
  uploadChatAttachment,
  deleteChatAttachment,
} from "@/lib/api";
import { toast } from "@/components/ui/toast";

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

  const abortControllerRef = useRef<AbortController | null>(null);
  const isMountedRef = useRef(false);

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
    setCurrentSessionId(sessionId);
    currentSessionIdRef.current = sessionId;
    onSessionSelected?.();
    setErrorMessage(null);
    const detailKey = queryKeys.sessionDetail(activeWorkspaceId, sessionId);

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
      if (!abortControllerRef.current) setMessages(hydrateMessages(detail));
      // [Sync] Update selected assistant if session was bound to an assistant
      if (detail.assistant_id && onAssistantMatched) {
        onAssistantMatched(detail.assistant_id);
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
  const turnPendingSyncRef = useRef(false);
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
      toast.info("Conversation deleted successfully.", "Session Removed");
    } catch (err: any) {
      toast.error(
        "Failed to delete conversation session.",
        "Delete Error",
      );
    }
  };

  const handleStopStreaming = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
      setIsStreaming(false);
    }
  };

  const handleSendMessage = async (content: string) => {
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

    const attachmentsToSend = [...pendingAttachments];
    setPendingAttachments([]);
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

    const controller = new AbortController();
    abortControllerRef.current = controller;

    // Retrieve client keys from localStorage if configured
    let apiKey: string | undefined = undefined;
    let baseUrl: string | undefined = undefined;

    if (typeof window !== "undefined") {
      const prov = modelConfig.providerId.toLowerCase();
      apiKey = localStorage.getItem(`api_key_${prov}`) || undefined;
      if (prov === "custom" || prov === "openrouter") {
        baseUrl = modelConfig.baseUrl || localStorage.getItem(`base_url_${prov}`) || undefined;
      }
    }

    await streamChatCompletion({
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
      apiKey,
      baseUrl,
      attachmentIds: attachmentsToSend.map((a) => a.id),
      abortSignal: controller.signal,
      onChunk: (delta) => {
        setMessages((prev) => {
          const updated = [...prev];
          const lastIndex = updated.length - 1;
          if (lastIndex >= 0 && updated[lastIndex].role === "assistant") {
            const prevCalls = updated[lastIndex].toolCalls;
            const finalizedCalls = prevCalls?.some(
              (c) => c.type === "think" && c.status === "running",
            )
              ? prevCalls.map((c) =>
                  c.type === "think" && c.status === "running"
                    ? { ...c, status: "done" as const }
                    : c,
                )
              : prevCalls;
            updated[lastIndex] = {
              ...updated[lastIndex],
              content: updated[lastIndex].content + delta,
              toolCalls: finalizedCalls,
            };
          }
          return updated;
        });
      },
      onToolEvent: (evt) => {
        if (evt.type === "approval_required" && evt.approval_id && evt.tool_name) {
          setPendingApproval({
            approvalId: evt.approval_id,
            toolName: evt.tool_name,
            arguments: evt.arguments,
            reason: evt.reason,
          });
          return;
        }
        if (evt.type === "tool_end") {
          setPendingApproval(null);
        }
        setMessages((prev) => {
          const updated = [...prev];
          const lastIndex = updated.length - 1;
          if (lastIndex < 0 || updated[lastIndex].role !== "assistant") {
            return prev;
          }
          const existing = updated[lastIndex].toolCalls ?? [];
          let nextCalls = [...existing];
          if (evt.type === "think_delta" && evt.delta) {
            const lastStep = nextCalls[nextCalls.length - 1];
            if (lastStep && lastStep.type === "think") {
              nextCalls[nextCalls.length - 1] = {
                ...lastStep,
                text: (lastStep.text ?? "") + evt.delta,
              };
            } else {
              nextCalls.push({
                id: `think-${nextCalls.length}`,
                type: "think",
                name: "Reasoning",
                status: "running",
                text: evt.delta,
              });
            }
          } else if (evt.type === "think" && evt.text) {
            nextCalls.push({
              id: `think-${nextCalls.length}`,
              type: "think",
              name: "Reasoning",
              status: "done",
              text: evt.text,
            });
          } else if (evt.type === "tool_start" && evt.tool_name) {
            nextCalls = nextCalls.map((c) =>
              c.type === "think" && c.status === "running"
                ? { ...c, status: "done" as const }
                : c,
            );
            nextCalls.push({
              id: `tool-${nextCalls.length}`,
              type: "tool",
              name: evt.tool_name,
              status: "running",
              arguments: evt.arguments,
            });
          } else if (evt.type === "tool_end" && evt.tool_name) {
            const idx = nextCalls.findLastIndex(
              (c) => c.name === evt.tool_name && c.status === "running",
            );
            const prevArgs = idx >= 0 ? nextCalls[idx].arguments : undefined;
            const resolved = {
              id: idx >= 0 ? nextCalls[idx].id : `tool-${nextCalls.length}`,
              type: "tool" as const,
              name: evt.tool_name,
              status: evt.ok === false ? ("error" as const) : ("done" as const),
              latencyMs: evt.latency_ms,
              arguments: prevArgs,
              output: evt.output,
            };
            if (idx >= 0) {
              nextCalls[idx] = resolved;
            } else {
              nextCalls = [...nextCalls, resolved];
            }
          }
          updated[lastIndex] = { ...updated[lastIndex], toolCalls: nextCalls };
          return updated;
        });
      },
      onFinish: () => {
        setMessages((prev) => {
          const updated = [...prev];
          const lastIndex = updated.length - 1;
          if (lastIndex >= 0 && updated[lastIndex].toolCalls?.length) {
            updated[lastIndex] = {
              ...updated[lastIndex],
              toolCalls: updated[lastIndex].toolCalls?.map((c) =>
                c.type === "think" && c.status === "running"
                  ? { ...c, status: "done" as const }
                  : c,
              ),
            };
          }
          return updated;
        });
        setPendingApproval(null);
        // [Cache Sync] Raised with the same render that ends streaming, so the sync effect
        // sees the final messages of this turn
        turnPendingSyncRef.current = true;
        setIsStreaming(false);
        abortControllerRef.current = null;
        // [Titles] The server may rename a conversation after its first turn
        void queryClient.invalidateQueries({
          queryKey: queryKeys.sessions(activeWorkspaceId),
          exact: true,
        });
      },
      onError: (err) => {
        setPendingApproval(null);
        setIsStreaming(false);
        abortControllerRef.current = null;
        if (err.name !== "AbortError" && !err.message.includes("aborted")) {
          toast.add({
            variant: "destructive",
            title: "Generation Error",
            description:
              err.message || "Failed to generate AI response from backend.",
            actionProps: {
              children: "Retry",
              onClick: () => handleRetryLastMessage(),
            },
          });
        }
      },
    });
  };

  const handleRetryLastMessage = () => {
    const lastUserMsg = [...messages].reverse().find((m) => m.role === "user");
    if (lastUserMsg) {
      handleSendMessage(lastUserMsg.content);
    }
  };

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
    handleRetryLastMessage,
    handleApprovalDecision,
    handleAttachFiles,
    handleRemoveAttachment,
  };
}
