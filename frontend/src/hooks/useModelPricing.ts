/**
 * Loads and mutates the workspace's user-defined model prices.
 */

import { useCallback, useState } from "react";
import { deleteModelPrice, fetchModelPricing, upsertModelPrice } from "@/lib/api";
import {
  ModelPriceUpsertPayload,
  ModelPriceUpsertResponse,
  PricingOverview,
} from "@/types/observability";
import { useKeyedQuery } from "./useKeyedQuery";

export interface UseModelPricingResult {
  overview: PricingOverview | null;
  isLoading: boolean;
  error: string | null;
  savePrice: (payload: ModelPriceUpsertPayload) => Promise<ModelPriceUpsertResponse>;
  removePrice: (priceId: string) => Promise<void>;
}

/**
 * Exposes the pricing overview and mutations that reload it after each change.
 *
 * @param onPricesChanged - Called after a save or delete so cost views can refresh.
 */
export function useModelPricing(onPricesChanged?: () => void): UseModelPricingResult {
  const [revision, setRevision] = useState(0);
  const query = useKeyedQuery(`prices|${revision}`, fetchModelPricing, "Failed to load prices.");

  const savePrice = useCallback(
    async (payload: ModelPriceUpsertPayload) => {
      const result = await upsertModelPrice(payload);
      setRevision((r) => r + 1);
      onPricesChanged?.();
      return result;
    },
    [onPricesChanged],
  );

  const removePrice = useCallback(
    async (priceId: string) => {
      await deleteModelPrice(priceId);
      setRevision((r) => r + 1);
      onPricesChanged?.();
    },
    [onPricesChanged],
  );

  return {
    overview: query.data,
    isLoading: query.isLoading,
    error: query.error,
    savePrice,
    removePrice,
  };
}
