import React from "react";
import { Layers } from "lucide-react";
import { cn } from "@/lib/utils";

interface ContextToggleButtonProps {
  isOpen: boolean;
  onToggle: () => void;
}

/**
 * Opens or closes the conversation's Context panel from the chat bar.
 */
export const ContextToggleButton: React.FC<ContextToggleButtonProps> = ({ isOpen, onToggle }) => (
  <button
    type="button"
    onClick={onToggle}
    aria-pressed={isOpen}
    title="See what the agent receives"
    className={cn(
      "flex items-center gap-1.5 rounded-md border px-2.5 py-0.5 text-[12px] transition-colors",
      isOpen ? "border-zinc-900 bg-zinc-900 text-white" : "border-zinc-200 bg-zinc-50 text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900",
    )}
  >
    <Layers className="h-3 w-3" /> Context
  </button>
);
