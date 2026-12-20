"use client";

import React from "react";
import { CheckCircle2, ChevronRight, Circle } from "lucide-react";
import { Button } from "@/components/ui/button";

interface ChecklistItemProps {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
  done: boolean;
  optional?: boolean;
  actionLabel: string;
  onAction: () => void;
}

/**
 * One step of the getting-started checklist: what to set up, whether it is done, and a button
 * that opens the page where it is configured.
 */
export const ChecklistItem: React.FC<ChecklistItemProps> = ({
  icon: Icon,
  title,
  description,
  done,
  optional = false,
  actionLabel,
  onAction,
}) => (
  <li className="flex items-center gap-3 py-2.5">
    {done ? (
      <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-label="Done" />
    ) : (
      <Circle className="h-4 w-4 shrink-0 text-zinc-300" aria-label="To do" />
    )}
    <Icon className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
    <div className="min-w-0 flex-1">
      <p className={`text-xs font-medium ${done ? "text-zinc-400 line-through" : "text-zinc-900"}`}>
        {title}
        {optional && <span className="ml-1.5 font-normal text-zinc-400">optional</span>}
      </p>
      {!done && <p className="mt-0.5 text-[12px] text-zinc-500">{description}</p>}
    </div>
    {!done && (
      <Button
        variant="outline"
        size="sm"
        onClick={onAction}
        className="h-7 shrink-0 gap-1 border-zinc-200 text-xs shadow-none"
      >
        {actionLabel}
        <ChevronRight className="h-3.5 w-3.5 text-zinc-400" />
      </Button>
    )}
  </li>
);
