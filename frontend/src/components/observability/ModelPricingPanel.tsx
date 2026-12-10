"use client";

import React from "react";
import { AlertTriangle, Pencil, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ModelPriceItem, PricingOverview, UnpricedModel } from "@/types/observability";
import { ErrorBanner } from "./ErrorBanner";
import { formatCount } from "./format";

interface ModelPricingPanelProps {
  overview: PricingOverview | null;
  isLoading: boolean;
  error: string | null;
  /** Whether the viewer may create, edit, or delete prices. */
  canEdit: boolean;
  onAdd: () => void;
  onEdit: (price: ModelPriceItem) => void;
  onPriceUnpriced: (model: UnpricedModel) => void;
  onDelete: (price: ModelPriceItem) => void;
}

function formatRate(value: number | null): string {
  return value === null ? "= input" : `$${value}`;
}

/**
 * Lists the workspace's model prices and the models used without one.
 */
export const ModelPricingPanel: React.FC<ModelPricingPanelProps> = ({
  overview,
  isLoading,
  error,
  canEdit,
  onAdd,
  onEdit,
  onPriceUnpriced,
  onDelete,
}) => {
  const prices = overview?.prices ?? [];
  const unpriced = overview?.unpriced_models ?? [];

  return (
    <div className="rounded-md border border-zinc-200 bg-white">
      <div className="flex items-center justify-between gap-3 p-4 pb-3">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900">Model pricing</h2>
          <p className="mt-0.5 text-[11px] text-zinc-500">
            USD per million tokens. Prices set here replace public list prices; models with neither stay unpriced.
          </p>
        </div>
        {canEdit && (
          <Button variant="outline" size="sm" onClick={onAdd}>
            <Plus className="w-3.5 h-3.5" />
            Add price
          </Button>
        )}
      </div>

      {error && (
        <div className="px-4 pb-3">
          <ErrorBanner message={error} />
        </div>
      )}

      {unpriced.length > 0 && (
        <div className="mx-4 mb-3 rounded-md border border-amber-200 bg-amber-50 p-3">
          <div className="flex items-center gap-2 text-xs font-medium text-amber-800">
            <AlertTriangle className="w-3.5 h-3.5" />
            Models used without a price
          </div>
          <ul className="mt-2 space-y-1.5">
            {unpriced.map((m) => (
              <li
                key={`${m.provider_config_id ?? m.provider_id}|${m.model}`}
                className="flex items-center justify-between gap-3 text-xs"
              >
                <span className="truncate text-amber-900">
                  <span className="font-medium">{m.model}</span>
                  <span className="text-amber-700"> · {m.provider_name}</span>
                  <span className="text-amber-700"> · {formatCount(m.calls)} calls</span>
                </span>
                {canEdit && m.can_price && (
                  <Button variant="outline" size="sm" onClick={() => onPriceUnpriced(m)}>
                    Set price
                  </Button>
                )}
                {!m.can_price && (
                  <span className="shrink-0 text-[11px] text-amber-700">Provider deleted</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-y border-zinc-100 text-left text-zinc-500">
              <th className="px-4 py-2 font-medium">Model</th>
              <th className="px-4 py-2 font-medium text-right">Input</th>
              <th className="px-4 py-2 font-medium text-right">Output</th>
              <th className="px-4 py-2 font-medium text-right">Cached input</th>
              <th className="px-4 py-2 font-medium text-right">Cache write</th>
              <th className="px-4 py-2" />
            </tr>
          </thead>
          <tbody className={isLoading ? "opacity-50" : undefined}>
            {prices.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-zinc-400">
                  {isLoading ? "Loading..." : "No prices defined yet."}
                </td>
              </tr>
            )}
            {prices.map((price) => (
              <tr key={price.id} className="border-b border-zinc-50 last:border-0">
                <td className="px-4 py-2.5">
                  <div className="font-medium text-zinc-900">{price.model}</div>
                  <div className="text-[11px] text-zinc-400">
                    {price.provider_name} · v{price.version}
                  </div>
                </td>
                <td className="px-4 py-2.5 text-right font-mono">${price.input_per_mtok}</td>
                <td className="px-4 py-2.5 text-right font-mono">${price.output_per_mtok}</td>
                <td className="px-4 py-2.5 text-right font-mono text-zinc-500">
                  {formatRate(price.cache_read_per_mtok)}
                </td>
                <td className="px-4 py-2.5 text-right font-mono text-zinc-500">
                  {formatRate(price.cache_write_per_mtok)}
                </td>
                <td className="px-4 py-2.5 text-right whitespace-nowrap">
                  {canEdit && (
                    <>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => onEdit(price)}
                        aria-label={`Edit price of ${price.model}`}
                      >
                        <Pencil className="w-3.5 h-3.5" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => onDelete(price)}
                        aria-label={`Delete price of ${price.model}`}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </Button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
