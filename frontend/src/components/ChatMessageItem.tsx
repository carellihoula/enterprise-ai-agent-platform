'use client';

/**
 * ChatMessageItem component with modern ChatGPT / Gemini styling.
 * Renders user messages as refined conversational bubbles and assistant messages
 * with rich Markdown, GitHub-flavored tables, code blocks with syntax highlighting, copy actions,
 * and React.memo optimization to ensure zero UI lag.
 */

import React, { useState, memo } from 'react';
import { Message } from '@/types/chat';
import { MarkdownRenderer } from '@/components/MarkdownRenderer';
import {
  Copy,
  Check,
  ThumbsUp,
  ThumbsDown,
  RotateCcw,
  FlaskConical,
} from 'lucide-react';
import { AgentTrace, LivePlan, RunStatusLine, StreamingCursor, UserMessageBubble } from '@/components/chat';
import { Button } from '@/components/ui/button';
import { cn, cleanSerializedContentBlocks } from '@/lib/utils';
import { useSmoothText } from '@/hooks/useSmoothText';

interface ChatMessageItemProps {
  message: Message;
  isStreaming?: boolean;
  onRetry?: () => void;
  /** Sends an edited version of this question; only set on user messages. */
  onEdit?: (content: string) => void;
  /** Saves this answer and its question as an evaluation case. */
  onAddToDataset?: () => void;
}

const BaseChatMessageItem: React.FC<ChatMessageItemProps> = ({
  message,
  isStreaming = false,
  onRetry,
  onEdit,
  onAddToDataset,
}) => {
  const isUser = message.role === 'user';
  const hasActiveStep = (message.toolCalls ?? []).some(
    (step) => step.status === 'running' || step.status === 'preparing'
  );
  // [Smooth Streaming] Fast models send answers in a few bursts; reveal them at a steady pace
  const displayedContent = useSmoothText(message.content, isStreaming && !isUser);
  const isRevealing = isStreaming || displayedContent.length < message.content.length;
  const [copied, setCopied] = useState(false);
  const [feedback, setFeedback] = useState<'liked' | 'disliked' | null>(null);

  const handleCopyMessage = async () => {
    try {
      // [Clipboard] Normalize serialized blocks and convert raw <br> tags to standard newlines for external editors
      const cleanContent = cleanSerializedContentBlocks(message.content).replace(/<br\s*\/?>/gi, '\n');
      await navigator.clipboard.writeText(cleanContent);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy text', err);
    }
  };

  return (
    <div className="w-full py-4 px-4 md:px-6 flex justify-center group transition-colors">
      {/* [Layout] Expanded container width to provide ample horizontal canvas for rich tables and code */}
      <div className="max-w-5xl w-full flex flex-col gap-2">
        {/* User Message Layout: Sleek Right-Aligned Bubble */}
        {isUser ? (
          <UserMessageBubble message={message} copied={copied} onCopy={handleCopyMessage} onEdit={onEdit} />
        ) : (
          /* Assistant Message Layout: Left-Aligned Rich Canvas */
          <div className="w-full space-y-1.5 min-w-0">
            <LivePlan steps={message.toolCalls} isActive={isStreaming} />
            <AgentTrace steps={message.toolCalls} isStreaming={isStreaming} />
            {isStreaming && (
              <RunStatusLine steps={message.toolCalls} />
            )}
            {/* Rich Markdown & Table Content */}
            <div className="min-w-0">
              <MarkdownRenderer content={displayedContent} isStreaming={isRevealing} />
              {/* [Single Indicator] The cursor follows the text, and blinks alone before the first
                  word; a running tool shows its status line instead */}
              {isRevealing && (displayedContent || !hasActiveStep) && <StreamingCursor />}
            </div>

            {/* Bottom Action Toolbar (Always visible, even without hover) */}
            {!isRevealing && message.content && (
              <div className="flex items-center gap-1 pt-1 text-zinc-400">
                {/* Copy Response Button (icon only, neutral check) */}
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={handleCopyMessage}
                  title={copied ? 'Copied' : 'Copy response'}
                  className="h-7 w-7 text-zinc-400 hover:text-zinc-700 hover:bg-zinc-100 rounded-md"
                >
                  {copied ? (
                    <Check className="w-3.5 h-3.5 text-zinc-700" />
                  ) : (
                    <Copy className="w-3.5 h-3.5" />
                  )}
                </Button>

                {/* Feedback: Thumbs Up */}
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => setFeedback(feedback === 'liked' ? null : 'liked')}
                  title="Good response"
                  className={cn(
                    'h-7 w-7 rounded-md hover:bg-zinc-100',
                    feedback === 'liked' ? 'text-zinc-900 bg-zinc-100 font-medium' : 'text-zinc-400 hover:text-zinc-700'
                  )}
                >
                  <ThumbsUp className="w-3.5 h-3.5" />
                </Button>

                {/* Feedback: Thumbs Down */}
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => setFeedback(feedback === 'disliked' ? null : 'disliked')}
                  title="Poor response"
                  className={cn(
                    'h-7 w-7 rounded-md hover:bg-zinc-100',
                    feedback === 'disliked' ? 'text-zinc-900 bg-zinc-100 font-medium' : 'text-zinc-400 hover:text-zinc-700'
                  )}
                >
                  <ThumbsDown className="w-3.5 h-3.5" />
                </Button>

                {onAddToDataset && (
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={onAddToDataset}
                    title="Add to an evaluation dataset"
                    aria-label="Add to an evaluation dataset"
                    className="h-7 w-7 text-zinc-400 hover:text-zinc-700 hover:bg-zinc-100 rounded-md"
                  >
                    <FlaskConical className="w-3.5 h-3.5" />
                  </Button>
                )}

                {/* Retry / Regenerate */}
                {onRetry && (
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={onRetry}
                    title="Regenerate response"
                    className="h-7 w-7 text-zinc-400 hover:text-zinc-700 hover:bg-zinc-100 rounded-md"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                  </Button>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

// [Performance] Memoize to avoid re-rendering entire conversation history on state changes
export const ChatMessageItem = memo(BaseChatMessageItem, (prev, next) => {
  return (
    prev.message.id === next.message.id &&
    prev.message.content === next.message.content &&
    // [Live Trace] Tool, thinking and plan updates change the steps, not the text
    prev.message.toolCalls === next.message.toolCalls &&
    prev.isStreaming === next.isStreaming &&
    // [Callbacks] Only its presence changes the toolbar; a new closure each render is ignored
    Boolean(prev.onAddToDataset) === Boolean(next.onAddToDataset) &&
    Boolean(prev.onEdit) === Boolean(next.onEdit) &&
    Boolean(prev.onRetry) === Boolean(next.onRetry)
  );
});
