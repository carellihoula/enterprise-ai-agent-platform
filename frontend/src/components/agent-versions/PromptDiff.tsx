import React, { useState } from "react";
import { UnfoldVertical } from "lucide-react";
import { cn } from "@/lib/utils";
import { GUTTER_BG, LINE_BG, MARKERS } from "./diffStyles";
import type { DiffLine, DiffRow } from "./versionDiff";

interface PromptDiffProps {
  rows: DiffRow[];
}

/**
 * One diff line with the old and new line numbers in the gutter, as on GitHub.
 */
const CodeLine: React.FC<{ line: DiffLine }> = ({ line }) => (
  <tr className={LINE_BG[line.kind]}>
    <td className={cn("w-10 px-2 text-right align-top select-none text-[#6e7781]", GUTTER_BG[line.kind])}>
      {line.oldNo ?? ""}
    </td>
    <td className={cn("w-10 px-2 text-right align-top select-none text-[#6e7781]", GUTTER_BG[line.kind])}>
      {line.newNo ?? ""}
    </td>
    <td className="w-5 pl-2 align-top select-none text-zinc-500">{MARKERS[line.kind]}</td>
    <td className="pr-4 whitespace-pre-wrap break-words text-[#1f2328]">{line.text || " "}</td>
  </tr>
);

/**
 * Unified, line-numbered diff of the instructions; folded unchanged lines expand on click.
 */
export const PromptDiff: React.FC<PromptDiffProps> = ({ rows }) => {
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  return (
    <table className="w-full border-collapse font-mono text-[12px] leading-5">
      <tbody>
        {rows.map((row, index) => {
          if (row.kind !== "skip") return <CodeLine key={index} line={row} />;
          if (expanded.has(index)) {
            return row.lines.map((line, k) => <CodeLine key={`${index}-${k}`} line={line} />);
          }
          const first = row.lines[0];
          return (
            <tr key={index} className="bg-[#ddf4ff] text-[#57606a]">
              <td colSpan={2} className="bg-[#b6e3ff] p-0">
                <button
                  type="button"
                  onClick={() => setExpanded(new Set(expanded).add(index))}
                  aria-label={`Show ${row.lines.length} hidden lines`}
                  className="flex w-full justify-center py-1 hover:bg-[#54aeff] hover:text-white"
                >
                  <UnfoldVertical className="w-3.5 h-3.5" />
                </button>
              </td>
              <td colSpan={2} className="px-2 py-1">
                @@ -{first.oldNo} +{first.newNo} @@ {row.lines.length} unchanged line
                {row.lines.length === 1 ? "" : "s"}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
};
