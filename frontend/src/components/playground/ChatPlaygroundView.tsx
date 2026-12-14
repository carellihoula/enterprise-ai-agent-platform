import React, { useRef, useEffect, useState } from "react";
import { ChatAttachment, Message, PendingApproval } from "@/types/chat";
import { ReasoningEffort } from "@/types/agent";
import { ChatMessageItem } from "@/components/ChatMessageItem";
import { ChatInput } from "@/components/ChatInput";
import { Sparkles } from "lucide-react";
import { PromptSuggestionsGrid } from "./PromptSuggestionsGrid";
import { ApprovalPromptCard } from "./ApprovalPromptCard";
import { AddToDatasetDialog } from "@/components/evals/AddToDatasetDialog";
import { cleanSerializedContentBlocks } from "@/lib/utils";

interface ChatPlaygroundViewProps {
  messages: Message[];
  isLoadingMessages: boolean;
  isStreaming: boolean;
  pendingApproval?: PendingApproval | null;
  isResolvingApproval?: boolean;
  onApprovalDecision?: (decision: "approve" | "reject") => void;
  pendingAttachments?: ChatAttachment[];
  isUploadingAttachment?: boolean;
  onAttachFiles?: (files: FileList | File[]) => void;
  onRemoveAttachment?: (attachmentId: string) => void;
  onSendMessage: (content: string) => void;
  onStopStreaming: () => void;
  onRetryLastMessage: () => void;
  onOpenAssistantPicker?: () => void;
  activeAssistantName?: string;
  /** Shown under the welcome title so users know what the agent is for. */
  activeAssistantDescription?: string | null;
  enableReasoning?: boolean;
  reasoningEffort?: ReasoningEffort;
  onReasoningEffortChange?: (effort: ReasoningEffort) => void;
  /** Agent of the conversation; answers can then be saved as evaluation cases. */
  agentId?: string | null;
}

/**
 * Message stream canvas and prompt input area for the Chat Playground view.
 */
export const ChatPlaygroundView: React.FC<ChatPlaygroundViewProps> = ({
  messages,
  isLoadingMessages,
  isStreaming,
  pendingApproval,
  isResolvingApproval = false,
  onApprovalDecision,
  pendingAttachments = [],
  isUploadingAttachment = false,
  onAttachFiles,
  onRemoveAttachment,
  onSendMessage,
  onStopStreaming,
  onRetryLastMessage,
  onOpenAssistantPicker,
  activeAssistantName,
  activeAssistantDescription,
  enableReasoning = false,
  reasoningEffort = "medium",
  onReasoningEffortChange,
  agentId = null,
}) => {
  const [caseDraft, setCaseDraft] = useState<{ question: string; answer: string } | null>(null);
  const chatScrollRef = useRef<HTMLDivElement>(null);
  const isUserScrolledUpRef = useRef<boolean>(false);

  // Detect user scroll position to avoid jerking viewport during active token streaming
  const handleScroll = () => {
    if (!chatScrollRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = chatScrollRef.current;
    const distanceFromBottom = scrollHeight - scrollTop - clientHeight;
    isUserScrolledUpRef.current = distanceFromBottom > 120;
  };

  // Smooth pin-to-bottom without animation jitter
  useEffect(() => {
    if (chatScrollRef.current && !isUserScrolledUpRef.current) {
      chatScrollRef.current.scrollTop = chatScrollRef.current.scrollHeight;
    }
  }, [messages, isStreaming]);

  return (
    <>
      <div
        ref={chatScrollRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto w-full bg-white"
      >
        {isLoadingMessages ? (
          <div className="flex items-center justify-center h-full text-zinc-500 gap-2 text-sm">
            <Sparkles className="w-4 h-4 animate-spin text-zinc-900" />
            Loading chat history...
          </div>
        ) : messages.length === 0 ? (
          <PromptSuggestionsGrid
            onSelectPrompt={onSendMessage}
            agentName={activeAssistantName}
            agentDescription={activeAssistantDescription}
          />
        ) : (
          <div className="py-4 divide-y divide-zinc-100/60">
            {messages.map((msg, index) => (
              <ChatMessageItem
                key={msg.id || `${msg.role}-${index}`}
                message={msg}
                isStreaming={
                  isStreaming &&
                  index === messages.length - 1 &&
                  msg.role === "assistant"
                }
                onRetry={
                  index === messages.length - 1 &&
                  msg.role === "assistant"
                    ? onRetryLastMessage
                    : undefined
                }
                onAddToDataset={
                  agentId && msg.role === "assistant" && messages[index - 1]?.role === "user"
                    ? () =>
                        setCaseDraft({
                          question: messages[index - 1].content,
                          answer: cleanSerializedContentBlocks(msg.content),
                        })
                    : undefined
                }
              />
            ))}
          </div>
        )}
      </div>

      {caseDraft && agentId && (
        <AddToDatasetDialog
          agentId={agentId}
          question={caseDraft.question}
          answer={caseDraft.answer}
          onClose={() => setCaseDraft(null)}
        />
      )}

      {pendingApproval && onApprovalDecision && (
        <ApprovalPromptCard
          approval={pendingApproval}
          isSubmitting={isResolvingApproval}
          onDecision={onApprovalDecision}
        />
      )}

      <ChatInput
        onSendMessage={onSendMessage}
        isLoading={isStreaming}
        onStopStreaming={onStopStreaming}
        onOpenAssistantPicker={onOpenAssistantPicker}
        activeAssistantName={activeAssistantName}
        enableReasoning={enableReasoning}
        reasoningEffort={reasoningEffort}
        onReasoningEffortChange={onReasoningEffortChange}
        pendingAttachments={pendingAttachments}
        isUploadingAttachment={isUploadingAttachment}
        onAttachFiles={onAttachFiles}
        onRemoveAttachment={onRemoveAttachment}
      />
    </>
  );
};
