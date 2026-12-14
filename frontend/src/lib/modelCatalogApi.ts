/**
 * HTTP client for the model catalog (`/models/catalog`): name suggestions and list prices.
 */

import { API_BASE_URL, apiFetch } from "@/lib/api";
import type { CatalogModel, CatalogResponse } from "@/types/modelCatalog";

const BASE = `${API_BASE_URL}/models/catalog`;

/** Known models of a provider; empty for providers the catalog does not know. */
export async function fetchCatalog(
  providerId: string,
  mode: "chat" | "embedding" = "chat",
): Promise<CatalogResponse> {
  const params = new URLSearchParams({ provider_id: providerId, mode });
  const res = await apiFetch(`${BASE}?${params}`);
  if (!res.ok) throw new Error("Could not load model suggestions.");
  return res.json();
}

/** What the catalog knows about one model, or null when it does not know it. */
export async function fetchCatalogModel(
  providerId: string,
  model: string,
): Promise<CatalogModel | null> {
  const params = new URLSearchParams({ provider_id: providerId, model });
  const res = await apiFetch(`${BASE}/model?${params}`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error("Could not load the model details.");
  return res.json();
}
