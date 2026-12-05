/**
 * Platform stdio policy and catalog of approved local MCP servers.
 */

import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { fetchMcpCatalog } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import type { McpCatalogServerDto, McpStdioMode } from "@/types/mcp";

const NO_SERVERS: McpCatalogServerDto[] = [];

/**
 * Loads the stdio mode and the approved servers. The catalog only changes with a deployment,
 * so it is cached for the whole session.
 */
export function useMcpCatalog() {
  const { activeWorkspaceId } = useAuth();
  const query = useQuery({
    queryKey: queryKeys.mcpCatalog(activeWorkspaceId),
    queryFn: fetchMcpCatalog,
    enabled: activeWorkspaceId !== null,
    staleTime: Infinity,
  });
  return {
    // [Safe Default] Until the policy is known, only the catalog is offered
    stdioMode: (query.data?.stdio_mode ?? "catalog") as McpStdioMode,
    catalog: query.data?.servers ?? NO_SERVERS,
    isLoading: query.isLoading,
  };
}
