import React from "react";
import { ArrowRight } from "lucide-react";
import type { FieldChange } from "./versionDiff";

interface ConfigChangesListProps {
  changes: FieldChange[];
}

/**
 * Field-by-field summary of what changed between two configurations.
 */
export const ConfigChangesList: React.FC<ConfigChangesListProps> = ({ changes }) => {
  if (changes.length === 0) {
    return <p className="text-[11px] text-zinc-500">No other setting changed.</p>;
  }
  return (
    <ul className="divide-y divide-zinc-100 rounded-md border border-zinc-200">
      {changes.map((change) => (
        <li key={change.label} className="grid grid-cols-[9rem_1fr] gap-3 px-3 py-2 text-[11px]">
          <span className="font-medium text-zinc-700">{change.label}</span>
          <span className="flex flex-wrap items-center gap-1.5 min-w-0">
            <span className="font-mono text-rose-700 break-all">{change.before}</span>
            <ArrowRight className="w-3 h-3 text-zinc-400 shrink-0" />
            <span className="font-mono text-emerald-700 break-all">{change.after}</span>
          </span>
        </li>
      ))}
    </ul>
  );
};
