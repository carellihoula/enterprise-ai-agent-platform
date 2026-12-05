/**
 * Display helpers shared by the agent trace components.
 */

/**
 * Formats a step duration for display.
 *
 * @param ms - Duration in milliseconds.
 * @returns A short label, empty when unknown.
 */
export function formatDuration(ms?: number): string {
  if (ms === undefined || ms === null) return "";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(1).replace(".", ",")} s`;
}

/**
 * Splits a tool name into its MCP server prefix and function name.
 *
 * @param fullName - Tool name, `server__fn` for MCP tools.
 * @returns The server (or "builtin") and the function name.
 */
export function splitToolName(fullName: string): { server: string; fn: string } {
  const sepIdx = fullName.indexOf("__");
  if (sepIdx > 0) {
    return {
      server: fullName.slice(0, sepIdx),
      fn: fullName.slice(sepIdx + 2),
    };
  }
  return { server: "builtin", fn: fullName };
}
