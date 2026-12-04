/**
 * Types for agent knowledge bases (RAG) and their documents.
 */

export type KnowledgeDocumentStatus = "pending" | "processing" | "ready" | "failed";
export interface KnowledgeBase {
  id: string;
  agent_id: string | null;
  name: string;
  embedding_provider_config_id: string | null;
  embedding_provider: string;
  embedding_model: string;
  embedding_dim: number;
  vision_enabled: boolean;
  /** Models configuration of the vision model; null with a model set means it was removed. */
  vision_provider_config_id: string | null;
  /** Chat model describing visual PDF pages; null means the agent's own chat model. */
  vision_model: string | null;
  document_count: number;
  ready_count: number;
  failed_count: number;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeBaseCreatePayload {
  agent_id: string;
  provider_config_id: string;
  embedding_model: string;
  vision_enabled: boolean;
  vision_provider_config_id?: string | null;
  vision_model?: string | null;
}

export interface KnowledgeBaseUpdatePayload {
  provider_config_id?: string;
  embedding_model?: string;
  vision_enabled?: boolean;
  /** Sent together with vision_model; vision_model null means the agent's chat model. */
  vision_provider_config_id?: string | null;
  vision_model?: string | null;
}

/** A chat model of a Models configuration, offered as the vision model of a knowledge base. */
export interface VisionOption {
  value: string;
  configId: string;
  model: string;
  label: string;
}

export interface VisionCheckResult {
  model: string | null;
  reads_images: boolean;
  message: string | null;
}

/** An embedding model of a Models configuration, offered to agent knowledge bases. */
export interface EmbeddingOption {
  value: string;
  configId: string;
  model: string;
  dimension: number;
  label: string;
}

export type VisualSignal = "images" | "vector_graphics" | "table" | "scanned";

export interface VisualPage {
  page: number;
  signals: VisualSignal[];
  metrics: Record<string, number>;
  skipped: boolean;
  vision?: "described" | "cached" | "failed" | "unavailable";
  vision_error?: string;
}

export interface KnowledgeDocument {
  id: string;
  knowledge_base_id: string;
  filename: string;
  file_type: string;
  size_bytes: number;
  status: KnowledgeDocumentStatus;
  error_message: string | null;
  chunk_count: number;
  visual_pages: VisualPage[];
  created_at: string;
  processed_at: string | null;
}

export interface KnowledgeUploadResult extends KnowledgeDocument {
  duplicate: boolean;
}

export interface KnowledgeSearchHit {
  content: string;
  filename: string;
  document_id: string;
  chunk_type: string;
  page_number: number | null;
  page_end: number | null;
  sheet: string | null;
  score: number;
}
