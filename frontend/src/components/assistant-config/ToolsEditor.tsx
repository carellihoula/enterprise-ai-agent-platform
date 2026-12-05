"use client";

import React, { useMemo, useState } from "react";
import { Cpu, Loader2, Plus, Server } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAgentToolCatalogs } from "@/hooks/useAgentToolCatalogs";
import type { McpServerDto } from "@/types/mcp";
import {
  CustomToolForm,
  CustomToolList,
  ToolPickerSection,
  type ToolPickerItem,
} from "./tools";

interface ToolsEditorProps {
  tools: Array<Record<string, unknown>>;
  onChange: (tools: Array<Record<string, unknown>>) => void;
}

const STATUS_CLASS: Record<string, string> = {
  connected: "bg-emerald-500",
  failed: "bg-red-500",
};

/**
 * Describes an MCP server the way the picker shows it.
 *
 * @param server - Workspace MCP server.
 * @returns The picker entry: transport badge, status dot and discovered tool count.
 */
function mcpServerItem(server: McpServerDto): ToolPickerItem {
  const fromCatalog = typeof server.extra?.catalog_id === "string";
  const transport = server.type === "stdio" ? (fromCatalog ? "catalog" : "stdio") : server.type;
  const count = server.tools_count ?? 0;
  return {
    name: server.name,
    badge: transport,
    statusClass: STATUS_CLASS[server.connection_status ?? ""] ?? "bg-zinc-400",
    description:
      server.connection_status === "connected"
        ? `${count} tool${count === 1 ? "" : "s"} discovered`
        : "Not tested yet: run a connection test in the MCP tab",
  };
}

/** Agent tool selection: native built-in tools, workspace MCP servers and custom tools. */
export const ToolsEditor: React.FC<ToolsEditorProps> = ({ tools, onChange }) => {
  const { builtinTools, mcpServers, isLoading } = useAgentToolCatalogs();
  const [showCustomForm, setShowCustomForm] = useState(false);

  const selectedOf = (type: string) =>
    new Set(
      tools
        .filter((tool) => String(tool.type ?? "").toLowerCase() === type)
        .map((tool) => String(tool.name ?? "")),
    );
  const selectedBuiltin = selectedOf("builtin");
  const selectedMcp = selectedOf("mcp");

  const builtinItems = useMemo<ToolPickerItem[]>(
    () =>
      builtinTools.map((tool) => ({
        name: tool.name,
        description: tool.description,
        badge: tool.category,
      })),
    [builtinTools],
  );
  const mcpItems = useMemo(() => mcpServers.map(mcpServerItem), [mcpServers]);

  const toggle = (type: "builtin" | "mcp", item: ToolPickerItem) => {
    const isSame = (tool: Record<string, unknown>) =>
      String(tool.type ?? "").toLowerCase() === type && String(tool.name ?? "") === item.name;
    if (tools.some(isSame)) {
      onChange(tools.filter((tool) => !isSame(tool)));
      return;
    }
    const description =
      type === "mcp" ? `MCP server (${item.badge ?? "remote"})` : item.description || undefined;
    onChange([...tools, { type, name: item.name, description }]);
  };

  const customTools = tools.filter((tool) => {
    const type = String(tool.type ?? "").toLowerCase();
    return type !== "builtin" && type !== "mcp";
  });

  return (
    <div className="space-y-5 border-b border-zinc-200 pb-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-zinc-900">
            Tools &amp; Capabilities
          </h2>
          <p className="mt-0.5 text-xs text-zinc-500">
            Select native built-in tools and connected MCP servers this agent can invoke.
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => setShowCustomForm((prev) => !prev)}
          className="gap-1.5 border-zinc-200 text-xs text-zinc-700 shadow-none hover:bg-zinc-50"
        >
          <Plus className="h-3.5 w-3.5" />
          <span>Add Custom</span>
        </Button>
      </div>

      {isLoading ? (
        <div className="flex items-center gap-2 py-2 text-xs text-zinc-500">
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
          <span>Loading available tools...</span>
        </div>
      ) : (
        <div className="space-y-5">
          <ToolPickerSection
            icon={Cpu}
            title="Native Built-in Tools"
            items={builtinItems}
            selected={selectedBuiltin}
            searchPlaceholder="Search built-in tools to add (e.g., sql, web, file)..."
            emptyCatalogMessage="No built-in tools are available."
            onToggle={(item) => toggle("builtin", item)}
          />
          <ToolPickerSection
            icon={Server}
            title="Connected MCP Servers"
            items={mcpItems}
            selected={selectedMcp}
            searchPlaceholder="Search MCP servers to add (e.g., github, time)..."
            emptyCatalogMessage="No MCP servers configured yet. Add servers in the MCP tab to attach them here."
            onToggle={(item) => toggle("mcp", item)}
          />
        </div>
      )}

      {showCustomForm && (
        <CustomToolForm
          onAdd={(tool) => {
            onChange([...tools, tool]);
            setShowCustomForm(false);
          }}
          onCancel={() => setShowCustomForm(false)}
        />
      )}

      {customTools.length > 0 && (
        <CustomToolList
          tools={customTools}
          onRemove={(tool) => onChange(tools.filter((item) => item !== tool))}
        />
      )}
    </div>
  );
};
