"use client";

import React, { useState } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ModelPriceUpsertPayload, ProviderOption } from "@/types/observability";
import { useCatalogModel } from "@/hooks/useModelCatalog";
import { CatalogPriceNote } from "./CatalogPriceNote";
import { PriceConversionPreview } from "./PriceConversionPreview";
import { PriceIdentity, PriceIdentityFields } from "./PriceIdentityFields";
import { PRICE_UNITS, PriceUnit, toPerMillion } from "./priceUnits";

export interface PriceFormInitial {
  provider_config_id: string | null;
  provider_id: string | null;
  provider_name: string;
  model: string;
  input_per_mtok?: number;
  output_per_mtok?: number;
  cache_read_per_mtok?: number | null;
  cache_write_per_mtok?: number | null;
  /** True when provider and model are fixed (editing or pricing a model seen in usage). */
  lockIdentity: boolean;
}

interface PriceFormDialogProps {
  initial: PriceFormInitial | null;
  /** Providers configured in Models, the only ones a new price can target. */
  providers: ProviderOption[];
  onClose: () => void;
  onSubmit: (payload: ModelPriceUpsertPayload) => Promise<void>;
}

type FieldKey = "input" | "output" | "cacheRead" | "cacheWrite";

function toField(value: number | null | undefined): string {
  return value === null || value === undefined ? "" : String(value);
}

function parsePrice(raw: string, required: boolean): number | null | "invalid" {
  const trimmed = raw.trim();
  if (!trimmed) return required ? "invalid" : null;
  const value = Number(trimmed);
  return Number.isFinite(value) && value >= 0 ? value : "invalid";
}

function previewValue(raw: string): number | null {
  const parsed = parsePrice(raw, false);
  return typeof parsed === "number" ? parsed : null;
}

function convert(value: number | null | "invalid", unit: PriceUnit): number | null {
  return typeof value === "number" ? toPerMillion(value, unit) : null;
}

/**
 * Form dialog creating or updating a model price, entered per 1K or per 1M tokens.
 */
export const PriceFormDialog: React.FC<PriceFormDialogProps> = ({
  initial,
  providers,
  onClose,
  onSubmit,
}) => (
  <Dialog open={initial !== null} onOpenChange={(open) => !open && onClose()}>
    <DialogContent className="max-w-md">
      {/* [Reset] Keyed form remounts with fresh state for each opened model */}
      {initial && (
        <PriceForm
          key={`${initial.provider_config_id ?? initial.provider_id}|${initial.model}`}
          initial={initial}
          providers={providers}
          onClose={onClose}
          onSubmit={onSubmit}
        />
      )}
    </DialogContent>
  </Dialog>
);

const PriceForm: React.FC<{
  initial: PriceFormInitial;
  providers: ProviderOption[];
  onClose: () => void;
  onSubmit: (payload: ModelPriceUpsertPayload) => Promise<void>;
}> = ({ initial, providers, onClose, onSubmit }) => {
  const [identity, setIdentity] = useState<PriceIdentity>({
    providerConfigId: initial.provider_config_id,
    providerId: initial.provider_id,
    model: initial.model,
  });
  const [fields, setFields] = useState<Record<FieldKey, string>>({
    input: toField(initial.input_per_mtok),
    output: toField(initial.output_per_mtok),
    cacheRead: toField(initial.cache_read_per_mtok),
    cacheWrite: toField(initial.cache_write_per_mtok),
  });
  // [Prefill] Stored prices are per 1M tokens, so editing always starts in that unit
  const [unit, setUnit] = useState<PriceUnit>("1M");
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const setField = (key: FieldKey, value: string) => setFields((f) => ({ ...f, [key]: value }));

  const providerId =
    identity.providerId ??
    providers.find((p) => p.config_id === identity.providerConfigId)?.provider_id ??
    null;
  const isNewPrice = initial.input_per_mtok === undefined;
  const { data: listed } = useCatalogModel(isNewPrice ? providerId : null, identity.model);
  const [prefilledFor, setPrefilledFor] = useState<string | null>(null);
  const untouched = Object.values(fields).every((v) => !v.trim());
  const hasListPrice = Boolean(listed && listed.input !== null && listed.output !== null);
  // [Prefill Once] Only a new price with empty fields is filled, never the person's own figures
  if (listed && hasListPrice && untouched && prefilledFor !== listed.model) {
    setPrefilledFor(listed.model);
    setUnit("1M");
    setFields({
      input: toField(listed.input),
      output: toField(listed.output),
      cacheRead: toField(listed.cache_read),
      cacheWrite: toField(listed.cache_write),
    });
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const input = parsePrice(fields.input, true);
    const output = parsePrice(fields.output, true);
    const cacheRead = parsePrice(fields.cacheRead, false);
    const cacheWrite = parsePrice(fields.cacheWrite, false);
    if ((!identity.providerConfigId && !identity.providerId) || !identity.model.trim()) {
      setError("Choose a provider and a model.");
      return;
    }
    if ([input, output, cacheRead, cacheWrite].includes("invalid")) {
      setError("Prices must be positive numbers. Input and output prices are required.");
      return;
    }
    setIsSaving(true);
    setError(null);
    try {
      await onSubmit({
        provider_config_id: identity.providerConfigId,
        provider_id: identity.providerConfigId ? null : identity.providerId,
        model: identity.model.trim(),
        input_per_mtok: convert(input, unit) as number,
        output_per_mtok: convert(output, unit) as number,
        cache_read_per_mtok: convert(cacheRead, unit),
        cache_write_per_mtok: convert(cacheWrite, unit),
      });
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save price.");
    } finally {
      setIsSaving(false);
    }
  };

  const priceInput = (key: FieldKey, label: string, placeholder: string) => (
    <div className="space-y-1.5">
      <Label htmlFor={`price-${key}`}>{label}</Label>
      <Input
        id={`price-${key}`}
        inputMode="decimal"
        placeholder={placeholder}
        value={fields[key]}
        onChange={(e) => setField(key, e.target.value)}
      />
    </div>
  );

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <DialogHeader>
        <DialogTitle className="text-base">Model price</DialogTitle>
        <DialogDescription className="text-xs">
          Enter prices in USD as shown on the provider&apos;s price page. Past calls of this model
          without a cost are priced with these values; already priced calls keep their cost.
        </DialogDescription>
      </DialogHeader>
      <div className="grid grid-cols-2 gap-3">
        <PriceIdentityFields
          providers={providers}
          value={identity}
          onChange={setIdentity}
          lockedProviderName={initial.lockIdentity ? initial.provider_name : undefined}
        />
        <div className="col-span-2 flex items-center justify-between gap-3 pt-1">
          <span className="text-xs font-medium text-zinc-700">Prices are</span>
          <TabsList aria-label="Price unit">
            {PRICE_UNITS.map((option) => (
              <TabsTrigger
                key={option.id}
                active={unit === option.id}
                onClick={() => setUnit(option.id)}
              >
                {option.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </div>
        {priceInput("input", "Input", "e.g. 2.50")}
        {priceInput("output", "Output", "e.g. 10.00")}
        {priceInput("cacheRead", "Cached input (optional)", "Defaults to input")}
        {priceInput("cacheWrite", "Cache write (optional)", "Defaults to input")}
      </div>
      {prefilledFor && <CatalogPriceNote />}
      {unit !== "1M" && (
        <PriceConversionPreview
          unit={unit}
          entries={[
            { label: "Input", value: previewValue(fields.input) },
            { label: "Output", value: previewValue(fields.output) },
            { label: "Cached input", value: previewValue(fields.cacheRead) },
            { label: "Cache write", value: previewValue(fields.cacheWrite) },
          ]}
        />
      )}
      {error && <p className="text-xs text-rose-600">{error}</p>}
      <DialogFooter>
        <Button type="button" variant="outline" size="sm" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" size="sm" disabled={isSaving}>
          {isSaving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          Save price
        </Button>
      </DialogFooter>
    </form>
  );
};
