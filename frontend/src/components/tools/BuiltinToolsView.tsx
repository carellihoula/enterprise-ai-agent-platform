"use client";

import React, { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Loader2, RefreshCw } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { fetchBuiltinTools, type BuiltinToolDescriptor } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import { useViewState } from "@/lib/viewStateStore";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { BuiltinToolCard } from "./BuiltinToolCard";
import { BuiltinToolDetail } from "./BuiltinToolDetail";

const NO_TOOLS: BuiltinToolDescriptor[] = [];

/**
 * Built-in tools page: the catalog of native tools, and the detail page of the one opened.
 */
export function BuiltinToolsView() {
  const { activeWorkspaceId } = useAuth();
  // [Cache] The tool catalog is cached, so returning to this page renders it instantly
  const toolsQuery = useQuery({
    queryKey: queryKeys.builtinTools(activeWorkspaceId),
    queryFn: fetchBuiltinTools,
  });
  const tools = toolsQuery.data ?? NO_TOOLS;
  // [Navigation] The open tool survives leaving the page, like the evaluation screens
  const [openName, setOpenName] = useViewState<string | null>(`tools:${activeWorkspaceId ?? "none"}:open`, null);
  const [filterQuery, setFilterQuery] = useState("");

  const filteredTools = useMemo(() => {
    const q = filterQuery.trim().toLowerCase();
    if (!q) return tools;
    return tools.filter((tool) =>
      [tool.name, tool.category, tool.doc?.summary ?? tool.description].some((text) => text.toLowerCase().includes(q)),
    );
  }, [tools, filterQuery]);

  const openTool = tools.find((tool) => tool.name === openName);
  if (openTool) return <BuiltinToolDetail key={openTool.name} tool={openTool} onBack={() => setOpenName(null)} />;

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-5xl space-y-6">
        <header className="flex flex-col gap-4 border-b border-zinc-200 pb-5 sm:flex-row sm:items-end sm:justify-between">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-zinc-900">Built-in Tools</h1>
              <Badge variant="secondary">{tools.length}</Badge>
            </div>
            <p className="text-xs text-zinc-500">
              Native tools that run inside the backend, ready to give to any agent. Open one to see what it does and try it.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Input
              value={filterQuery}
              onChange={(e) => setFilterQuery(e.target.value)}
              placeholder="Filter tools…"
              className="h-8 w-56 text-xs"
            />
            <Button variant="outline" size="sm" className="gap-1.5 text-xs" onClick={() => void toolsQuery.refetch()} disabled={toolsQuery.isFetching}>
              <RefreshCw className={`h-3.5 w-3.5 ${toolsQuery.isFetching ? "animate-spin" : ""}`} />
              Refresh
            </Button>
          </div>
        </header>

        {toolsQuery.isLoading && <Loader2 className="h-4 w-4 animate-spin text-zinc-400" />}
        {toolsQuery.error && <p className="text-xs text-rose-600">{toolsQuery.error.message}</p>}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {filteredTools.map((tool) => (
            <BuiltinToolCard key={tool.name} tool={tool} onOpen={setOpenName} />
          ))}
        </div>
        {!toolsQuery.isLoading && tools.length > 0 && filteredTools.length === 0 && (
          <p className="rounded-xl border border-dashed border-zinc-300 px-4 py-8 text-center text-xs text-zinc-500">
            No built-in tool matches your filter.
          </p>
        )}
      </div>
    </div>
  );
}
