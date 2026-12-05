/**
 * Catalogs an agent can pick tools from: native built-in tools and the workspace MCP servers.
 */

import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { fetchBuiltinTools, fetchMcpConfig, type BuiltinToolDescriptor } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import type { McpServerDto } from "@/types/mcp";

const NO_TOOLS: BuiltinToolDescriptor[] = [];
const NO_SERVERS: McpServerDto[] = [];

/**
 * Loads both catalogs from the shared cache, so the Tools and MCP pages and the agent
 * configuration always show the same data.
 */
export function useAgentToolCatalogs() {
  const { activeWorkspaceId } = useAuth();
  const builtinQuery = useQuery({
    queryKey: queryKeys.builtinTools(activeWorkspaceId),
    queryFn: fetchBuiltinTools,
    enabled: activeWorkspaceId !== null,
  });
  // [Shared Cache] Same key as the MCP page, so servers saved there appear here at once
  const mcpQuery = useQuery({
    queryKey: queryKeys.mcpConfig(activeWorkspaceId, null),
    queryFn: () => fetchMcpConfig(),
    enabled: activeWorkspaceId !== null,
  });
  return {
    builtinTools: builtinQuery.data ?? NO_TOOLS,
    mcpServers: mcpQuery.data?.servers ?? NO_SERVERS,
    isLoading: builtinQuery.isLoading || mcpQuery.isLoading,
  };
}
