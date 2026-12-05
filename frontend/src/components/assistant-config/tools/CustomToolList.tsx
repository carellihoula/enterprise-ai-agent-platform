import React from "react";
import { Trash2, Wrench } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

interface CustomToolListProps {
  tools: Array<Record<string, unknown>>;
  onRemove: (tool: Record<string, unknown>) => void;
}

/** Custom tools declared on the agent, each removable. */
export const CustomToolList: React.FC<CustomToolListProps> = ({ tools, onRemove }) => (
  <div className="space-y-1.5">
    {tools.map((tool, index) => (
      <div
        key={`${String(tool.name)}-${index}`}
        className="flex items-center justify-between rounded-md border border-zinc-200 bg-zinc-50/50 px-3 py-2 text-xs"
      >
        <div className="flex items-center gap-2">
          <Wrench className="h-3.5 w-3.5 text-zinc-500" />
          <span className="font-mono font-medium text-zinc-900">{String(tool.name)}</span>
          <Badge variant="outline" className="text-[10px]">
            {String(tool.type)}
          </Badge>
        </div>
        <Button
          type="button"
          size="icon"
          variant="ghost"
          aria-label={`Remove ${String(tool.name)}`}
          className="h-6 w-6 text-zinc-400 hover:text-red-600"
          onClick={() => onRemove(tool)}
        >
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      </div>
    ))}
  </div>
);
