import React from "react";
import { cn } from "@/lib/utils";
import { GUTTER_BG, LINE_BG, MARKERS } from "./diffStyles";
import type { DiffLine } from "./versionDiff";

interface ConfigChangesListProps {
  lines: Array<DiffLine & { label: string }>;
}

/**
 * Setting changes as diff lines: the setting name in the gutter, the old value removed and
 * the new value added.
 */
export const ConfigChangesList: React.FC<ConfigChangesListProps> = ({ lines }) => (
  <table className="w-full border-collapse font-mono text-[12px] leading-5">
    <tbody>
      {lines.map((line, index) => (
        <tr key={index} className={LINE_BG[line.kind]}>
          <td
            className={cn(
              "w-40 px-2 align-top whitespace-nowrap select-none text-[#57606a]",
              GUTTER_BG[line.kind]
            )}
          >
            {line.label}
          </td>
          <td className="w-5 pl-2 align-top select-none text-zinc-500">{MARKERS[line.kind]}</td>
          <td className="pr-4 whitespace-pre-wrap break-all text-[#1f2328]">{line.text}</td>
        </tr>
      ))}
    </tbody>
  </table>
);
