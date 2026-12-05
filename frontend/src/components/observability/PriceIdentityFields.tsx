"use client";

import React, { useMemo } from "react";
import { Combobox } from "@/components/ui/combobox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ProviderOption } from "@/types/observability";

export interface PriceIdentity {
  /** Configured provider UUID; null only for providers used through environment keys. */
  providerConfigId: string | null;
  /** Adapter identifier, sent only when there is no configuration. */
  providerId: string | null;
  model: string;
}

interface PriceIdentityFieldsProps {
  providers: ProviderOption[];
  value: PriceIdentity;
  onChange: (value: PriceIdentity) => void;
  /** When set, provider and model are fixed and shown read-only with this provider name. */
  lockedProviderName?: string;
}

/**
 * Provider and model pickers of the price form, restricted to what is configured in Models.
 */
export const PriceIdentityFields: React.FC<PriceIdentityFieldsProps> = ({
  providers,
  value,
  onChange,
  lockedProviderName,
}) => {
  const providerOptions = useMemo(
    () =>
      providers.map((p) => ({
        id: p.config_id,
        label: p.name,
        keywords: [p.name, p.provider_id],
      })),
    [providers],
  );
  const selectedProvider = providers.find((p) => p.config_id === value.providerConfigId);
  const modelOptions = useMemo(
    () => (selectedProvider?.models ?? []).map((m) => ({ id: m, label: m, keywords: [m] })),
    [selectedProvider],
  );

  if (lockedProviderName !== undefined) {
    return (
      <>
        <div className="space-y-1.5">
          <Label htmlFor="price-provider">Provider</Label>
          <Input id="price-provider" value={lockedProviderName} disabled />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="price-model">Model</Label>
          <Input id="price-model" value={value.model} disabled />
        </div>
      </>
    );
  }

  return (
    <>
      <div className="space-y-1.5">
        <Label>Provider</Label>
        <Combobox
          options={providerOptions}
          value={value.providerConfigId}
          // [Consistency] Changing provider clears the model: models belong to one provider
          onChange={(configId) =>
            onChange({ providerConfigId: configId, providerId: null, model: "" })
          }
          placeholder="Choose a provider"
          searchPlaceholder="Search providers..."
          emptyText="No provider configured in Models."
          triggerClassName="sm:w-full"
        />
      </div>
      <div className="space-y-1.5">
        <Label>Model</Label>
        <Combobox
          options={modelOptions}
          value={value.model || null}
          onChange={(model) => onChange({ ...value, model })}
          placeholder={selectedProvider ? "Choose a model" : "Choose a provider first"}
          searchPlaceholder="Search models..."
          emptyText="No model declared for this provider in Models."
          triggerClassName="sm:w-full"
          disabled={!selectedProvider}
        />
      </div>
    </>
  );
};
