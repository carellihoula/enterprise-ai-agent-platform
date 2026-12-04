"use client";

import React from "react";
import { BookOpen, Loader2 } from "lucide-react";
import { useKnowledgeBases } from "@/hooks/useKnowledgeBases";
import { useEmbeddingOptions, useVisionOptions } from "@/hooks/useKnowledgeSettings";
import { NewKnowledgeSetup } from "./NewKnowledgeSetup";
import { KnowledgeBasePanel } from "./KnowledgeBasePanel";

interface KnowledgeSectionProps {
  agentId: string | null;
  onOpenModelsConfig?: () => void;
}

/**
 * Header shared by every state of the section.
 */
const SectionHeader: React.FC = () => (
  <div>
    <h2 className="flex items-center gap-1.5 text-sm font-semibold tracking-tight text-zinc-900">
      <BookOpen className="h-4 w-4" />
      Knowledge Base (RAG)
    </h2>
    <p className="mt-0.5 text-xs text-zinc-500">Files this agent can search and cite in its answers.</p>
  </div>
);

/**
 * Container of an agent's single knowledge base: pick an embedding model from Models and drop
 * files (the base is created on the first upload), then manage them.
 */
const AgentKnowledge: React.FC<{ agentId: string; onOpenModelsConfig?: () => void }> = ({
  agentId,
  onOpenModelsConfig,
}) => {
  const { bases, isLoading, error, createBase, updateBase, deleteBase, reindexBase } =
    useKnowledgeBases(agentId);
  const { options, isLoading: optionsLoading } = useEmbeddingOptions();
  const { options: visionOptions } = useVisionOptions();
  const base = bases[0];

  if (isLoading || optionsLoading) {
    return (
      <div className="flex justify-center py-6">
        <Loader2 className="h-4 w-4 animate-spin text-zinc-400" />
      </div>
    );
  }
  if (error) return <p className="text-[11px] text-red-600">{error}</p>;

  if (!base) {
    return (
      <NewKnowledgeSetup
        agentId={agentId}
        options={options}
        visionOptions={visionOptions}
        onCreateBase={createBase}
        onOpenModelsConfig={onOpenModelsConfig}
      />
    );
  }

  return (
    <KnowledgeBasePanel
      key={base.id}
      base={base}
      agentId={agentId}
      options={options}
      visionOptions={visionOptions}
      onUpdate={(payload) => updateBase(base.id, payload)}
      onReindex={() => reindexBase(base.id)}
      onDelete={() => deleteBase(base.id)}
    />
  );
};

/**
 * Knowledge base section of the agent configuration. Files can only be attached to a saved
 * agent, because the knowledge base belongs to an existing agent.
 */
export const KnowledgeSection: React.FC<KnowledgeSectionProps> = ({ agentId, onOpenModelsConfig }) => (
  <div className="space-y-4 border-b border-zinc-200 pb-6">
    <SectionHeader />
    {agentId ? (
      <AgentKnowledge agentId={agentId} onOpenModelsConfig={onOpenModelsConfig} />
    ) : (
      <p className="rounded-md border border-dashed border-zinc-300 px-4 py-5 text-center text-[11px] text-zinc-500">
        Create the agent first, then attach PDF, Markdown, ODT, CSV or Excel files for it to search.
      </p>
    )}
  </div>
);
