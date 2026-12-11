import React, { useMemo } from "react";
import { cn } from "@/lib/utils";
import { diffLines, foldUnchanged } from "./versionDiff";

interface PromptDiffProps {
  before: string;
  after: string;
}

const LINE_STYLES = {
  same: "text-zinc-600",
  added: "bg-emerald-50 text-emerald-900",
  removed: "bg-rose-50 text-rose-900",
} as const;

const MARKERS = { same: " ", added: "+", removed: "-" } as const;

/**
 * Line-by-line diff of two instruction texts.
 */
export const PromptDiff: React.FC<PromptDiffProps> = ({ before, after }) => {
  const rows = useMemo(() => foldUnchanged(diffLines(before, after)), [before, after]);
  if (before === after) {
    return <p className="text-[12px] text-zinc-500">Instructions are identical.</p>;
  }
  return (
    <div className="rounded-md border border-zinc-200 max-h-96 overflow-auto font-mono text-[12px] leading-5">
      {rows.map((row, index) =>
        row.kind === "skip" ? (
          <div key={index} className="px-2 py-0.5 bg-zinc-50 text-zinc-400 select-none">
            ⋯ {row.count} unchanged line{row.count === 1 ? "" : "s"}
          </div>
        ) : (
          <div key={index} className={cn("flex px-2 whitespace-pre-wrap", LINE_STYLES[row.kind])}>
            <span className="w-4 shrink-0 select-none text-zinc-400">{MARKERS[row.kind]}</span>
            <span className="min-w-0 break-words">{row.text || " "}</span>
          </div>
        )
      )}
    </div>
  );
};
