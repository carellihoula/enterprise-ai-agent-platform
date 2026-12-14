/** Capability flags the model catalog reports. */
export type ModelCapability = "tools" | "vision" | "reasoning";

/** One known model, from the bundled copy of LiteLLM's model list. */
export interface CatalogModel {
  provider: string;
  model: string;
  mode: "chat" | "embedding";
  context_window: number | null;
  max_output_tokens: number | null;
  /** List prices in USD per million tokens. */
  input: number | null;
  output: number | null;
  cache_read: number | null;
  cache_write: number | null;
  capabilities: ModelCapability[];
  deprecation_date: string | null;
  /** The provider has retired the model. */
  deprecated: boolean;
}

export interface CatalogInfo {
  source: string;
  license: string;
  updated_at: string;
}

export interface CatalogResponse {
  info: CatalogInfo;
  models: CatalogModel[];
}
