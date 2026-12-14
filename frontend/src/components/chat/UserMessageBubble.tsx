'use client';

import React, { useState } from 'react';
import { Check, Copy, Pencil } from 'lucide-react';
import { AttachmentBadges } from '@/components/playground/AttachmentBadges';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';
import type { Message } from '@/types/chat';

interface UserMessageBubbleProps {
  message: Message;
  copied: boolean;
  onCopy: () => void;
  /** Sends an edited question; everything after it is replaced by the new answer. */
  onEdit?: (content: string) => void;
}

/**
 * A question of the user: a right-aligned bubble with copy and, when allowed, in-place editing.
 */
export const UserMessageBubble: React.FC<UserMessageBubbleProps> = ({ message, copied, onCopy, onEdit }) => {
  const [draft, setDraft] = useState<string | null>(null);
  const trimmed = draft?.trim() ?? '';

  const submit = () => {
    if (!trimmed || !onEdit) return;
    onEdit(trimmed);
    setDraft(null);
  };

  if (draft !== null) {
    return (
      <div className="flex flex-col items-end self-end w-full sm:max-w-[75%] space-y-2">
        <Textarea
          autoFocus
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              submit();
            } else if (e.key === 'Escape') {
              setDraft(null);
            }
          }}
          rows={Math.min(8, Math.max(2, draft.split('\n').length))}
          aria-label="Edit your question"
          className="text-sm bg-white"
        />
        <div className="flex items-center gap-2">
          <span className="text-[11px] text-zinc-400 mr-1">The answers after this question will be replaced.</span>
          <Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => setDraft(null)}>
            Cancel
          </Button>
          <Button size="sm" className="h-7 text-xs" disabled={!trimmed} onClick={submit}>
            Send
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col items-end self-end max-w-[85%] sm:max-w-[75%] space-y-1.5">
      {message.attachments && message.attachments.length > 0 && (
        <div className="flex justify-end">
          <AttachmentBadges attachments={message.attachments} compact />
        </div>
      )}
      <div className="bg-zinc-100 text-zinc-900 rounded-2xl rounded-tr-xs px-4 py-2.5 text-sm leading-relaxed font-normal border border-zinc-200/80 break-words whitespace-pre-wrap">
        {message.content}
      </div>
      {/* Actions for the question (icons only, displayed on hover) */}
      <div
        className={cn(
          'flex items-center gap-0.5 pr-1 pt-0.5 transition-opacity duration-150',
          copied ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'
        )}
      >
        {onEdit && (
          <Button
            variant="ghost"
            size="icon"
            onClick={() => setDraft(message.content)}
            title="Edit"
            aria-label="Edit question"
            className="h-6 w-6 text-zinc-400 hover:text-zinc-700 hover:bg-zinc-100 rounded-md"
          >
            <Pencil className="w-3 h-3" />
          </Button>
        )}
        <Button
          variant="ghost"
          size="icon"
          onClick={onCopy}
          title={copied ? 'Copied' : 'Copy'}
          className="h-6 w-6 text-zinc-400 hover:text-zinc-700 hover:bg-zinc-100 rounded-md"
        >
          {copied ? <Check className="w-3 h-3 text-zinc-700" /> : <Copy className="w-3 h-3" />}
        </Button>
      </div>
    </div>
  );
};
