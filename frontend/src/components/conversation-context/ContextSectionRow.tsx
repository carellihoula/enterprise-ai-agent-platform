import React, { useState } from "react";
import { ChevronRight, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { ContextSection } from "@/types/conversationContext";
import { SECTION_COLORS, formatShare, formatTokens } from "./sectionStyles";

interface ContextSectionRowProps {
  section: ContextSection;
  /** Context budget, to show each part's share of it. */
  budget: number;
  /** Memories already forgotten in this visit, hidden from the list. */
  forgottenIds: Set<string>;
  onForgetMemory: (memoryId: string) => void;
}

/**
 * One part of the context, expandable to read what the agent received.
 */
export const ContextSectionRow: React.FC<ContextSectionRowProps> = ({ section, budget, forgottenIds, onForgetMemory }) => {
  const [open, setOpen] = useState(false);
  const items = (section.items ?? []).filter((item) => !item.id || !forgottenIds.has(item.id));
  const canExpand = Boolean(section.text) || items.length > 0;

  return (
    <div className="border-b border-zinc-100 last:border-0">
      <button
        type="button"
        disabled={!canExpand}
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center gap-2 py-2 text-left enabled:hover:bg-zinc-50 rounded-md px-1"
      >
        <ChevronRight className={cn("h-3.5 w-3.5 shrink-0 text-zinc-400 transition-transform", open && "rotate-90", !canExpand && "opacity-0")} />
        <span className={cn("h-2.5 w-2.5 shrink-0 rounded-[3px]", SECTION_COLORS[section.key])} />
        <span className="flex-1 truncate text-xs text-zinc-800">
          {section.label}
          {items.length > 0 && <span className="ml-1 text-zinc-400">({items.length})</span>}
        </span>
        <span className="w-12 text-right font-mono text-[11px] text-zinc-700">{formatTokens(section.tokens)}</span>
        <span className="w-12 text-right font-mono text-[11px] text-zinc-400">{formatShare(section.tokens, budget)}</span>
      </button>
      {open && (
        <div className="space-y-2 pb-3 pl-7 pr-1">
          {section.key === "tools" && (
            <div className="flex flex-wrap gap-1">
              {items.map((item) => (
                <span key={item.name} className="rounded border border-zinc-200 bg-zinc-50 px-1.5 py-0.5 font-mono text-[11px] text-zinc-700">
                  {item.name}
                </span>
              ))}
            </div>
          )}
          {section.key === "memories" &&
            items.map((item) => (
              <div key={item.id} className="flex items-start gap-2 rounded-md border border-zinc-200 p-2">
                <p className="flex-1 text-[12px] text-zinc-700">
                  {item.type && <span className="mr-1 font-mono text-[10px] uppercase text-zinc-400">{item.type}</span>}
                  {item.content}
                </p>
                <Button
                  variant="ghost"
                  size="icon"
                  title="Forget this memory"
                  aria-label="Forget this memory"
                  className="h-6 w-6 shrink-0 text-zinc-400 hover:text-red-600"
                  onClick={() => item.id && onForgetMemory(item.id)}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            ))}
          {section.text && section.key !== "memories" && (
            <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-zinc-50 p-2 font-mono text-[11px] leading-relaxed text-zinc-700">
              {section.text}
            </pre>
          )}
        </div>
      )}
    </div>
  );
};
