import React from "react";
import { Check } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

/** One selectable entry of a tool catalog (a built-in tool or an MCP server). */
export interface ToolPickerItem {
  name: string;
  description: string;
  badge?: string;
  /** Tailwind background class of a status dot, when the entry has a live status. */
  statusClass?: string;
}

interface ToolPickerListProps {
  items: ToolPickerItem[];
  selected: Set<string>;
  emptyMessage: string;
  onToggle: (item: ToolPickerItem) => void;
}

/** Scrollable catalog list with a checkbox per row. */
export const ToolPickerList: React.FC<ToolPickerListProps> = ({
  items,
  selected,
  emptyMessage,
  onToggle,
}) => (
  <div className="max-h-60 divide-y divide-zinc-100 overflow-y-auto rounded-lg border border-zinc-200 bg-white">
    {items.length === 0 ? (
      <p className="px-3 py-2.5 text-xs text-zinc-500">{emptyMessage}</p>
    ) : (
      items.map((item) => {
        const active = selected.has(item.name);
        return (
          <button
            key={item.name}
            type="button"
            onClick={() => onToggle(item)}
            aria-pressed={active}
            className={cn(
              "flex w-full cursor-pointer items-start justify-between gap-2 px-3 py-2 text-left transition-colors",
              active ? "bg-zinc-50" : "hover:bg-zinc-50/70",
            )}
          >
            <div className="min-w-0 space-y-0.5">
              <div className="flex items-center gap-1.5">
                {item.statusClass && (
                  <span className={cn("h-2 w-2 shrink-0 rounded-full", item.statusClass)} />
                )}
                <span className="truncate font-mono text-xs font-medium text-zinc-900">
                  {item.name}
                </span>
                {item.badge && (
                  <Badge variant="outline" className="px-1.5 py-0 text-[10px]">
                    {item.badge}
                  </Badge>
                )}
              </div>
              <p className="line-clamp-1 text-[11px] text-zinc-500">{item.description}</p>
            </div>
            <span
              className={cn(
                "mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border",
                active ? "border-zinc-900 bg-zinc-900 text-white" : "border-zinc-300 bg-white",
              )}
            >
              {active && <Check className="h-3 w-3" />}
            </span>
          </button>
        );
      })
    )}
  </div>
);
