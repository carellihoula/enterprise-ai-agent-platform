import React from "react";
import { cn } from "@/lib/utils";

interface StatTileProps {
  label: string;
  value: React.ReactNode;
  hint?: React.ReactNode;
  valueClassName?: string;
}

/**
 * A key figure of a run: label, large value and a short explanation.
 */
export const StatTile: React.FC<StatTileProps> = ({ label, value, hint, valueClassName }) => (
  <div className="rounded-xl border border-zinc-200 bg-white px-4 py-3">
    <div className="text-xs font-medium text-zinc-500">{label}</div>
    <div className={cn("mt-1 text-xl font-semibold tabular-nums text-zinc-900", valueClassName)}>
      {value}
    </div>
    {hint && <div className="mt-0.5 text-xs text-zinc-400">{hint}</div>}
  </div>
);
