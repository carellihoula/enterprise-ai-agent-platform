import React, { useState } from "react";
import { ChevronDown, ChevronRight, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { DiffStat } from "./DiffStat";
import { FILE_BORDER, FILE_HEADER_BG } from "./diffStyles";

interface DiffFileProps {
  icon: LucideIcon;
  title: string;
  added: number;
  removed: number;
  children: React.ReactNode;
}

/**
 * One collapsible "file" of a GitHub-style diff: header with name and stats, then its lines.
 */
export const DiffFile: React.FC<DiffFileProps> = ({ icon: Icon, title, added, removed, children }) => {
  const [open, setOpen] = useState(true);
  const Chevron = open ? ChevronDown : ChevronRight;
  return (
    <div className={cn("rounded-md border overflow-hidden", FILE_BORDER)}>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className={cn(
          "flex w-full items-center gap-2 px-3 py-2 text-left",
          FILE_HEADER_BG,
          open && cn("border-b", FILE_BORDER)
        )}
      >
        <Chevron className="w-4 h-4 text-zinc-500 shrink-0" />
        <DiffStat added={added} removed={removed} />
        <Icon className="w-4 h-4 text-zinc-500 shrink-0" />
        <span className="font-mono text-[12px] font-semibold text-zinc-900 truncate">{title}</span>
      </button>
      {open && <div className="max-h-[32rem] overflow-auto">{children}</div>}
    </div>
  );
};
