/**
 * Knowledge settings: embedding models declared in Models, and the workspace vision model.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { useMemo } from "react";
import { listProviderConfigs } from "@/lib/api";
import { clearVisionConfig, fetchVisionConfig, saveVisionConfig } from "@/lib/knowledgeApi";
import { queryKeys } from "@/lib/queryKeys";
import type { WorkspaceProviderConfigDto } from "@/types/agent";
import type { EmbeddingOption, VisionConfig, VisionConfigPayload } from "@/types/knowledge";

const NO_CONFIGS: WorkspaceProviderConfigDto[] = [];
const PROVIDER_NAMES: Record<string, string> = {
  gemini: "Google Gemini",
  google: "Google Gemini",
  openai: "OpenAI",
  mistral: "Mistral AI",
  mistralai: "Mistral AI",
};

/**
 * Lists the embedding models declared in Models, across every provider configuration.
 */
export function useEmbeddingOptions() {
  const { activeWorkspaceId } = useAuth();
  const query = useQuery({
    queryKey: queryKeys.providerConfigs(activeWorkspaceId),
    queryFn: listProviderConfigs,
    enabled: activeWorkspaceId !== null,
  });
  const configs = query.data ?? NO_CONFIGS;
  const options = useMemo<EmbeddingOption[]>(
    () =>
      configs.flatMap((config) =>
        (config.embedding_models ?? []).map((entry) => ({
          value: `${config.id}::${entry.name}`,
          configId: config.id,
          model: entry.name,
          dimension: entry.dimension,
          label: `${config.custom_name || PROVIDER_NAMES[config.provider_id] || config.provider_id} · ${entry.name}`,
        })),
      ),
    [configs],
  );
  return { options, isLoading: query.isLoading };
}

/**
 * Loads the workspace vision model (null means text only) and exposes save and clear.
 */
export function useVisionConfig() {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: queryKeys.visionConfig(activeWorkspaceId),
    queryFn: fetchVisionConfig,
    enabled: activeWorkspaceId !== null,
  });
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: queryKeys.knowledge(activeWorkspaceId) });

  const save = useMutation({ mutationFn: saveVisionConfig, onSuccess: refresh });
  const clear = useMutation({ mutationFn: clearVisionConfig, onSuccess: refresh });

  return {
    vision: (query.data ?? null) as VisionConfig | null,
    isLoading: query.isLoading,
    saveVision: (payload: VisionConfigPayload) => save.mutateAsync(payload),
    clearVision: () => clear.mutateAsync(),
  };
}
