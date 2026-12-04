"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { listProviderConfigs } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import type { WorkspaceProviderConfigDto } from "@/types/agent";
import { VisionModelSection } from "./VisionModelSection";

const NO_CONFIGS: WorkspaceProviderConfigDto[] = [];

/**
 * Knowledge (RAG) page: the workspace vision model (embedding models live in Models).
 */
export const KnowledgeView: React.FC = () => {
  const { activeWorkspaceId } = useAuth();
  // [Key Reuse] Models configurations are offered as key sources for the vision model
  const { data: configs = NO_CONFIGS } = useQuery({
    queryKey: queryKeys.providerConfigs(activeWorkspaceId),
    queryFn: listProviderConfigs,
    enabled: activeWorkspaceId !== null,
  });

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="mx-auto max-w-4xl space-y-8">
        <header className="border-b border-zinc-200 pb-5">
          <h1 className="text-lg font-semibold tracking-tight text-zinc-900">Knowledge (RAG)</h1>
          <p className="mt-1 text-xs text-zinc-500">
            Settings used to index the files attached to agents. Embedding models are added per
            provider in Models; each agent picks one in its configuration, then uploads its files.
          </p>
        </header>
        <VisionModelSection configs={configs} />
      </div>
    </div>
  );
};
