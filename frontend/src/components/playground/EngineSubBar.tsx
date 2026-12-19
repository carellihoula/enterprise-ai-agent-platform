import React from "react";

interface EngineSubBarProps {
  /** Controls shown at the right of the bar (e.g. the context panel toggle). */
  leading?: React.ReactNode;
}

/**
 * Thin toolbar displayed at the top of the chat playground.
 *
 * Args:
 *   leading (React.ReactNode, optional): Controls rendered in the bar.
 *
 * Returns:
 *   JSX.Element: The toolbar row.
 */
export const EngineSubBar: React.FC<EngineSubBarProps> = ({ leading }) => {
  return (
    <div className="px-6 py-1.5 flex items-center justify-end gap-2 shrink-0 bg-white">
      {leading}
    </div>
  );
};
