"use client";

import React from "react";
import { cn } from "@/lib/utils";

interface TerminalNodeProps {
  icon: React.ReactNode;
  iconClassName: string;
  kicker: string;
  title: string;
  hint: string;
  selected: boolean;
  children?: React.ReactNode;
}

/**
 * Shared look of the Start and Result nodes: a compact card with a coloured icon tile.
 */
export const TerminalNode: React.FC<TerminalNodeProps> = ({
  icon,
  iconClassName,
  kicker,
  title,
  hint,
  selected,
  children,
}) => (
  <div
    className={cn(
      "flex w-[280px] items-center gap-3 rounded-2xl border bg-white px-3.5 py-3 shadow-[0_1px_3px_rgba(24,24,27,0.06),0_4px_12px_-4px_rgba(24,24,27,0.08)]",
      selected ? "border-zinc-900 ring-4 ring-zinc-900/5" : "border-zinc-200",
    )}
  >
    <span className={cn("flex h-10 w-10 items-center justify-center rounded-xl text-white shadow-sm", iconClassName)}>
      {icon}
    </span>
    <div className="min-w-0 leading-tight">
      <p className="text-[10px] font-semibold uppercase tracking-wide text-zinc-400">{kicker}</p>
      <p className="mt-0.5 text-[13px] font-semibold text-zinc-900">{title}</p>
      <p className="mt-0.5 truncate text-[11px] text-zinc-500">{hint}</p>
    </div>
    {children}
  </div>
);
