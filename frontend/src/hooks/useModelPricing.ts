/**
 * Loads and mutates the workspace's user-defined model prices through React Query.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { deleteModelPrice, fetchModelPricing, upsertModelPrice } from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import {
  ModelPriceUpsertPayload,
  ModelPriceUpsertResponse,
  PricingOverview,
} from "@/types/observability";

export interface UseModelPricingResult {
  overview: PricingOverview | null;
  isLoading: boolean;
  error: string | null;
  savePrice: (payload: ModelPriceUpsertPayload) => Promise<ModelPriceUpsertResponse>;
  removePrice: (priceId: string) => Promise<void>;
}

/**
 * Exposes the pricing overview and mutations. A price change re-prices past calls on the
 * server, so every cached observability query of the workspace is invalidated.
 */
export function useModelPricing(): UseModelPricingResult {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: queryKeys.pricing(activeWorkspaceId),
    queryFn: fetchModelPricing,
    enabled: activeWorkspaceId !== null,
  });

  // [Consistency] Costs shown in summaries and breakdowns change with prices
  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: queryKeys.observability(activeWorkspaceId) });

  const save = useMutation({ mutationFn: upsertModelPrice, onSuccess: invalidate });
  const remove = useMutation({ mutationFn: deleteModelPrice, onSuccess: invalidate });

  return {
    overview: query.data ?? null,
    isLoading: query.isLoading,
    error: query.error
      ? query.error instanceof Error
        ? query.error.message
        : "Failed to load prices."
      : null,
    savePrice: save.mutateAsync,
    removePrice: remove.mutateAsync,
  };
}
