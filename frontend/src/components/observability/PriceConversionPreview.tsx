"use client";

import React from "react";
import { ArrowRight } from "lucide-react";
import { formatPerMillion, PriceUnit, toPerMillion } from "./priceUnits";

export interface PreviewEntry {
  label: string;
  /** Parsed price in the selected unit, or null when the field is empty or invalid. */
  value: number | null;
}

interface PriceConversionPreviewProps {
  unit: PriceUnit;
  entries: PreviewEntry[];
}

/**
 * Shows the stored per-million equivalent of the entered prices, so a unit mix-up
 * (e.g. a per-token price typed as per-1K) is visible before saving.
 */
export const PriceConversionPreview: React.FC<PriceConversionPreviewProps> = ({
  unit,
  entries,
}) => {
  const filled = entries.filter((e): e is { label: string; value: number } => e.value !== null);
  if (filled.length === 0) return null;

  return (
    <div className="rounded-md border border-zinc-200 bg-zinc-50 px-3 py-2">
      <div className="flex items-center gap-1.5 text-[11px] font-medium text-zinc-600">
        <ArrowRight className="w-3 h-3" />
        Saved as price per 1M tokens
      </div>
      <dl className="mt-1.5 grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
        {filled.map((entry) => (
          <div key={entry.label} className="flex justify-between gap-2">
            <dt className="text-zinc-500">{entry.label}</dt>
            <dd className="font-mono text-zinc-900">
              {formatPerMillion(toPerMillion(entry.value, unit))}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
};
