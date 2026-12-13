"use client";

import React, { useState } from "react";
import { toast } from "@/components/ui/toast";
import { useAuth } from "@/contexts/AuthContext";
import { useModelPricing } from "@/hooks/useModelPricing";
import { ModelPriceItem } from "@/types/observability";
import { ModelPricingPanel } from "./ModelPricingPanel";
import { PriceFormDialog, PriceFormInitial } from "./PriceFormDialog";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";

/**
 * Container wiring the pricing panel, the price form dialog, and pricing mutations.
 */
export function ModelPricingSection() {
  // [Cache] Saving a price invalidates the workspace's cost figures through React Query
  const { overview, isLoading, error, savePrice, removePrice } = useModelPricing();
  const [formInitial, setFormInitial] = useState<PriceFormInitial | null>(null);
  const { hasPermission } = useAuth();
  // [RBAC] Mirrors the API: prices are managed by whoever may configure providers
  const canEdit = hasPermission("agents:write");

  const editPrice = (price: ModelPriceItem) => setFormInitial({ ...price, lockIdentity: true });

  const newPrice = () =>
    setFormInitial({
      provider_config_id: null,
      provider_id: null,
      provider_name: "",
      model: "",
      lockIdentity: false,
    });

  const confirm = useConfirmDialog();
  const deletePrice = async (price: ModelPriceItem) => {
    try {
      await removePrice(price.id);
    } catch (err) {
      toast.add({
        title: "Failed to delete price",
        description: err instanceof Error ? err.message : "Unknown error",
        variant: "destructive",
      });
    }
  };

  return (
    <>
      <ModelPricingPanel
        overview={overview}
        isLoading={isLoading}
        error={error}
        canEdit={canEdit}
        onAdd={newPrice}
        onEdit={editPrice}
        onPriceUnpriced={(m) =>
          setFormInitial({
            provider_config_id: m.provider_config_id,
            provider_id: m.provider_id,
            provider_name: m.provider_name,
            model: m.model,
            lockIdentity: true,
          })
        }
        onDelete={(price) =>
          confirm.ask({
            title: `Delete the price of ${price.model}?`,
            description: "Its calls show no cost until a new price is set; past costs keep their value.",
            onConfirm: () => deletePrice(price),
          })
        }
      />
      <PriceFormDialog
        initial={formInitial}
        providers={overview?.providers ?? []}
        onClose={() => setFormInitial(null)}
        onSubmit={async (payload) => {
          await savePrice(payload);
        }}
      />
      {confirm.dialog}
    </>
  );
}
