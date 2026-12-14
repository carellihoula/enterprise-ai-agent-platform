import { useQuery } from "@tanstack/react-query";
import { fetchCatalog, fetchCatalogModel } from "@/lib/modelCatalogApi";
import { queryKeys } from "@/lib/queryKeys";

/** The catalog changes only with a platform release, so it is fetched once per visit. */
const FOREVER = { staleTime: Infinity, gcTime: Infinity, retry: false } as const;

/**
 * Known models of a provider, to suggest names while typing.
 *
 * @param providerId Provider identifier; nothing is fetched while it is empty.
 * @param mode Chat or embedding models.
 */
export function useModelCatalog(providerId: string | null, mode: "chat" | "embedding" = "chat") {
  return useQuery({
    queryKey: queryKeys.modelCatalog(providerId ?? "", mode),
    queryFn: () => fetchCatalog(providerId as string, mode),
    enabled: Boolean(providerId),
    ...FOREVER,
  });
}

/**
 * What the catalog knows about one model, such as its list prices.
 *
 * @param providerId Provider identifier.
 * @param model Model name; nothing is fetched for very short names, which are still being typed.
 */
export function useCatalogModel(providerId: string | null, model: string) {
  const name = model.trim();
  return useQuery({
    queryKey: queryKeys.catalogModel(providerId ?? "", name),
    queryFn: () => fetchCatalogModel(providerId as string, name),
    enabled: Boolean(providerId) && name.length >= 3,
    ...FOREVER,
  });
}
