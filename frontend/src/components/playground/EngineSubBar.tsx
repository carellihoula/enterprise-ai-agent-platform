import React from "react";
import { ModelConfigState } from "@/types/chat";

interface EngineSubBarProps {
  modelConfig: ModelConfigState;
  /** Opens the agent's configuration; omitted for roles that cannot edit agents. */
  onToggleViewMode?: () => void;
  /** Optional control shown before the engine badge (e.g. live/draft switch). */
  leading?: React.ReactNode;
}

/**
 * Minimalist model engine badge displayed at top of the chat playground.
 */
export const EngineSubBar: React.FC<EngineSubBarProps> = ({
  modelConfig,
  onToggleViewMode,
  leading,
}) => {
  return (
    <div className="px-6 py-1.5 flex items-center justify-end gap-2 shrink-0 bg-white">
      {leading}
      <button
        type="button"
        onClick={onToggleViewMode}
        disabled={!onToggleViewMode}
        title={onToggleViewMode ? "Click to view assistant configuration" : undefined}
        className="text-[12px] text-zinc-600 enabled:hover:text-zinc-900 bg-zinc-50 enabled:hover:bg-zinc-100 px-2.5 py-0.5 rounded-md border border-zinc-200 transition-colors flex items-center gap-1.5 shadow-none enabled:cursor-pointer"
      >
        <span className="w-1.5 h-1.5 rounded-full bg-zinc-900" />
        <span className="text-zinc-400 font-sans">Engine:</span>
        <span className="text-zinc-900 font-mono font-medium">
          {modelConfig.providerId}{modelConfig.modelName ? ` / ${modelConfig.modelName}` : ""}
        </span>
      </button>
    </div>
  );
};
