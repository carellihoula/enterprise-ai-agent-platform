/**
 * Providers offered in the Knowledge (RAG) page and how they map to Models configurations.
 */

import type { WorkspaceProviderConfigDto } from "@/types/agent";

export interface ProviderChoice {
  id: string;
  label: string;
  /** Whether the provider needs an API key (hosted providers bill per call). */
  needsKey: boolean;
  /** Whether the provider is reached through a custom endpoint URL. */
  needsBaseUrl: boolean;
}

/** Providers that offer embeddings. */
export const EMBEDDING_PROVIDERS: ProviderChoice[] = [
  { id: "openai", label: "OpenAI", needsKey: true, needsBaseUrl: false },
  { id: "gemini", label: "Google Gemini", needsKey: true, needsBaseUrl: false },
  { id: "mistral", label: "Mistral AI", needsKey: true, needsBaseUrl: false },
  { id: "custom", label: "Custom (OpenAI-compatible)", needsKey: false, needsBaseUrl: true },
  { id: "ollama", label: "Ollama", needsKey: false, needsBaseUrl: false },
];

/** Providers whose chat models can read images. */
export const VISION_PROVIDERS: ProviderChoice[] = [
  { id: "openai", label: "OpenAI", needsKey: true, needsBaseUrl: false },
  { id: "anthropic", label: "Anthropic", needsKey: true, needsBaseUrl: false },
  { id: "gemini", label: "Google Gemini", needsKey: true, needsBaseUrl: false },
  { id: "mistral", label: "Mistral AI", needsKey: true, needsBaseUrl: false },
  { id: "groq", label: "Groq", needsKey: true, needsBaseUrl: false },
  { id: "openrouter", label: "OpenRouter", needsKey: true, needsBaseUrl: false },
  { id: "custom", label: "Custom (OpenAI-compatible)", needsKey: false, needsBaseUrl: true },
];

const ALIASES: Record<string, string> = { google: "gemini", mistralai: "mistral", claude: "anthropic" };

/** Maps provider id variants (``google``, ``mistralai``) to one id. */
export function normalizeProviderId(providerId: string): string {
  const clean = providerId.toLowerCase().trim();
  return ALIASES[clean] ?? clean;
}

/**
 * Models configurations of a provider that can be reused: with a key for hosted providers,
 * with a base URL for custom ones.
 */
export function reusableConfigs(
  configs: WorkspaceProviderConfigDto[],
  provider: ProviderChoice,
): WorkspaceProviderConfigDto[] {
  return configs.filter(
    (config) =>
      normalizeProviderId(config.provider_id) === provider.id &&
      (provider.needsKey ? config.has_api_key : !provider.needsBaseUrl || Boolean(config.base_url)),
  );
}

/** Display name of a Models configuration: its custom name, else the provider name. */
export function configLabel(config: WorkspaceProviderConfigDto): string {
  return config.custom_name || providerLabel(config.provider_id);
}

/** Display name of a provider id. */
export function providerLabel(providerId: string): string {
  const id = normalizeProviderId(providerId);
  return (
    [...EMBEDDING_PROVIDERS, ...VISION_PROVIDERS].find((provider) => provider.id === id)?.label ??
    providerId
  );
}
