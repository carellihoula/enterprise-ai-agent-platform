import React from "react";

const TOOLS: [string, string][] = [
  ["web_search", "allow"],
  ["fetch_webpage", "allow"],
  ["extract_pdf_text", "allow"],
  ["jira.create_issue", "ask"],
  ["github.delete_branch", "deny"],
];

const SERVERS: [string, string, number][] = [
  ["jira", "http", 14],
  ["github", "stdio", 22],
  ["postgres-readonly", "sse", 3],
];

const POLICY_STYLE: Record<string, string> = {
  allow: "text-emerald-600",
  ask: "text-(--lp-accent)",
  deny: "text-red-600",
};

/**
 * An agent's tool configuration, rendered as a plain table of tools and policies.
 */
export const ToolsMock: React.FC = () => (
  <div className="overflow-hidden rounded-xl border border-(--lp-border-strong) bg-(--lp-surface) font-mono text-[12.5px]">
    <div className="flex justify-between border-b border-(--lp-border) px-4 py-2.5 text-[11px] text-(--lp-subtle)">
      <span>tool</span>
      <span>policy</span>
    </div>
    {TOOLS.map(([name, policy]) => (
      <div key={name} className="flex justify-between border-b border-(--lp-border) px-4 py-2.5">
        <span>{name}</span>
        <span className={POLICY_STYLE[policy]}>{policy}</span>
      </div>
    ))}
    <div className="bg-(--lp-bg-alt) px-4 py-3">
      <p className="text-[11px] text-(--lp-subtle)">mcp servers</p>
      {SERVERS.map(([name, transport, tools]) => (
        <div key={name} className="mt-2 flex items-center gap-3">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
          <span>{name}</span>
          <span className="text-(--lp-subtle)">{transport}</span>
          <span className="ml-auto text-(--lp-muted)">{tools} tools</span>
        </div>
      ))}
    </div>
  </div>
);
