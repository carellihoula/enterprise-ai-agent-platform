import React from "react";

/**
 * Blinking caret shown where the answer is being written, including before its first word.
 */
export const StreamingCursor: React.FC = () => (
  <span
    aria-hidden="true"
    className="inline-block h-[1.1em] w-[2px] translate-y-[0.15em] rounded-full bg-zinc-900 animate-caret-blink"
  />
);
