import React from "react";
import { ChevronRight } from "lucide-react";
import type { BuiltinToolDescriptor } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { ToolIcon } from "./toolIcons";

interface BuiltinToolCardProps {
  tool: BuiltinToolDescriptor;
  onOpen: (name: string) => void;
}

/**
 * Catalog card of a built-in tool: icon, name, category and a one-line summary.
 */
export const BuiltinToolCard: React.FC<BuiltinToolCardProps> = ({ tool, onOpen }) => {
  return (
    <button
      type="button"
      onClick={() => onOpen(tool.name)}
      className="group flex w-full items-start gap-3 rounded-xl border border-zinc-200 bg-white p-4 text-left transition-colors hover:border-zinc-300 hover:bg-zinc-50 cursor-pointer"
    >
      <div className="rounded-md bg-primary/10 p-2 text-primary">
        <ToolIcon name={tool.name} className="h-4 w-4" />
      </div>
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-mono text-sm font-semibold text-zinc-900">{tool.name}</h2>
          <Badge variant="outline" className="text-xs">{tool.category}</Badge>
        </div>
        <p className="line-clamp-2 text-xs text-zinc-500">{tool.doc?.summary ?? tool.description}</p>
      </div>
      <ChevronRight className="mt-1 h-4 w-4 shrink-0 text-zinc-300 group-hover:text-zinc-500" />
    </button>
  );
};
