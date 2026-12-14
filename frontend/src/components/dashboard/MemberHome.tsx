import React from "react";
import { Bot } from "lucide-react";
import { AssistantCard } from "@/components/assistants";
import { useAuth } from "@/contexts/AuthContext";
import type { Agent } from "@/types/agent";

interface MemberHomeProps {
  agents: Agent[];
  isLoading: boolean;
  onChatWithAgent: (agent: Agent) => void;
}

/**
 * Home of roles that use agents without building them: the agents shared with them, one click
 * away from a conversation, instead of the builder dashboard of providers and workflows.
 */
export const MemberHome: React.FC<MemberHomeProps> = ({ agents, isLoading, onChatWithAgent }) => {
  const { user } = useAuth();
  // [Release Gate] Agents still being built are not offered until they are published
  const published = agents.filter((agent) => agent.active_version_id);
  const displayName = user?.full_name?.trim().split(/\s+/)[0] || user?.email?.split("@")[0] || "there";

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-6xl space-y-6">
        <header className="border-b border-zinc-200 pb-5">
          <h1 className="text-xl font-bold tracking-tight text-zinc-900 sm:text-2xl">Hello, {displayName}</h1>
          <p className="mt-1 text-xs text-zinc-500">Pick an agent to start a conversation.</p>
        </header>
        {isLoading ? (
          <p className="p-12 text-center font-mono text-xs text-zinc-400">Loading your agents…</p>
        ) : published.length === 0 ? (
          <div className="space-y-2 rounded-lg border border-dashed border-zinc-300 p-12 text-center">
            <Bot className="mx-auto h-5 w-5 text-zinc-400" />
            <h3 className="text-xs font-semibold text-zinc-900">No agent shared with you yet</h3>
            <p className="mx-auto max-w-sm text-xs text-zinc-500">
              Agents appear here once a builder or an admin of this workspace shares one with you.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {published.map((agent) => (
              <AssistantCard key={agent.id} assistant={agent} onSelect={onChatWithAgent} onChatWithAssistant={onChatWithAgent} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
