import React from "react";
import { cn } from "@/lib/utils";

interface DiffStatProps {
  added: number;
  removed: number;
}

/** GitHub shows five squares, colored in proportion to additions and deletions. */
const BLOCKS = 5;

/**
 * Addition and deletion counts with GitHub's five-square bar.
 */
export const DiffStat: React.FC<DiffStatProps> = ({ added, removed }) => {
  const total = added + removed;
  const green = total ? Math.round((added / total) * BLOCKS) : 0;
  const red = total ? Math.min(BLOCKS - green, Math.round((removed / total) * BLOCKS)) : 0;
  return (
    <span className="inline-flex items-center gap-2 font-mono text-[12px] font-semibold">
      <span className="text-[#1a7f37]">+{added}</span>
      <span className="text-[#d1242f]">−{removed}</span>
      <span className="inline-flex gap-px" aria-hidden>
        {Array.from({ length: BLOCKS }, (_, index) => (
          <span
            key={index}
            className={cn(
              "w-2 h-2 rounded-[2px]",
              index < green ? "bg-[#1f883d]" : index < green + red ? "bg-[#cf222e]" : "bg-[#d0d7de]"
            )}
          />
        ))}
      </span>
    </span>
  );
};
