/**
 * Knowledge settings derived from Models: embedding models and chat models offered for vision,
 * plus the vision test of a chosen model.
 */

import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { useMemo } from "react";
import { listProviderConfigs } from "@/lib/api";
import { checkVisionModel } from "@/lib/knowledgeApi";
import { queryKeys } from "@/lib/queryKeys";
import type { WorkspaceProviderConfigDto } from "@/types/agent";
import type { EmbeddingOption, VisionOption } from "@/types/knowledge";
import type { EvalJudgeConfig } from "@/types/eval";

const NO_CONFIGS: WorkspaceProviderConfigDto[] = [];
const PROVIDER_NAMES: Record<string, string> = {
  gemini: "Google Gemini",
  google: "Google Gemini",
  openai: "OpenAI",
  mistral: "Mistral AI",
  mistralai: "Mistral AI",
  anthropic: "Anthropic",
  groq: "Groq",
  openrouter: "OpenRouter",
};

/**
 * Display name of a Models configuration.
 */
const configLabel = (config: WorkspaceProviderConfigDto): string =>
  config.custom_name || PROVIDER_NAMES[config.provider_id] || config.provider_id;

/**
 * Loads the Models configurations of the active workspace (shared cache with Models).
 */
function useProviderConfigs() {
  const { activeWorkspaceId } = useAuth();
  const query = useQuery({
    queryKey: queryKeys.providerConfigs(activeWorkspaceId),
    queryFn: listProviderConfigs,
    enabled: activeWorkspaceId !== null,
  });
  return { configs: query.data ?? NO_CONFIGS, isLoading: query.isLoading };
}

/**
 * Lists the embedding models declared in Models, across every provider configuration.
 */
export function useEmbeddingOptions() {
  const { configs, isLoading } = useProviderConfigs();
  const options = useMemo<EmbeddingOption[]>(
    () =>
      configs.flatMap((config) =>
        (config.embedding_models ?? []).map((entry) => ({
          value: `${config.id}::${entry.name}`,
          configId: config.id,
          model: entry.name,
          dimension: entry.dimension,
          label: `${configLabel(config)} · ${entry.name}`,
        })),
      ),
    [configs],
  );
  return { options, isLoading };
}

/**
 * Lists the chat models declared in Models, which can be chosen to describe visual PDF pages.
 */
export function useVisionOptions() {
  const { configs, isLoading } = useProviderConfigs();
  const options = useMemo<VisionOption[]>(
    () =>
      configs.flatMap((config) =>
        (config.models ?? []).map((model) => ({
          value: `${config.id}::${model}`,
          configId: config.id,
          model,
          label: `${configLabel(config)} · ${model}`,
        })),
      ),
    [configs],
  );
  return { options, isLoading };
}

/**
 * Tests whether a chosen vision model reads images. `choice` is null until the builder picks a
 * model, so opening a saved agent never spends a call on the test.
 */
export function useVisionCheck(
  agentId: string,
  choice: { value: string; configId: string | null; model: string | null } | null,
) {
  const { activeWorkspaceId } = useAuth();
  return useQuery({
    queryKey: queryKeys.visionCheck(activeWorkspaceId, agentId, choice?.value ?? ""),
    queryFn: () => checkVisionModel(agentId, choice?.configId ?? null, choice?.model ?? null),
    enabled: activeWorkspaceId !== null && choice !== null,
    // [Cost] A model's ability to read images does not change; test it once per session
    staleTime: Infinity,
    retry: false,
  });
}

export interface JudgeModelOption {
  value: string;
  label: string;
  judge: EvalJudgeConfig;
}

/**
 * Lists the chat models declared in Models, which can score evaluations as an LLM judge.
 */
export function useJudgeModelOptions() {
  const { configs, isLoading } = useProviderConfigs();
  const options = useMemo<JudgeModelOption[]>(
    () =>
      configs.flatMap((config) =>
        (config.models ?? []).map((model) => {
          const judge: EvalJudgeConfig = {
            provider_id: config.provider_id,
            // [Agents Parity] Only custom endpoints are told apart by their configuration
            provider_config_id: config.provider_id === "custom" ? config.id : null,
            model_name: model,
          };
          return { value: judgeOptionValue(judge), label: `${configLabel(config)} · ${model}`, judge };
        }),
      ),
    [configs],
  );
  return { options, isLoading };
}

/**
 * Stable select value of a judge model.
 */
export const judgeOptionValue = (judge: EvalJudgeConfig): string =>
  `${judge.provider_id}::${judge.provider_config_id ?? ""}::${judge.model_name}`;
