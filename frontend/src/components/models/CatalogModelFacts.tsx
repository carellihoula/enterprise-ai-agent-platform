import React from "react";
import { Brain, Eye, Wrench } from "lucide-react";
import type { CatalogModel, ModelCapability } from "@/types/modelCatalog";

const CAPABILITIES: Record<ModelCapability, { icon: typeof Wrench; label: string }> = {
  tools: { icon: Wrench, label: "Calls tools" },
  vision: { icon: Eye, label: "Reads images" },
  reasoning: { icon: Brain, label: "Reasons before answering" },
};

/** Compact token count: 128000 becomes "128K", 1048576 becomes "1M". */
export function formatWindow(tokens: number): string {
  if (tokens >= 1_000_000) return `${Math.round(tokens / 100_000) / 10}M`;
  return tokens >= 1000 ? `${Math.round(tokens / 1000)}K` : String(tokens);
}

function formatPrice(value: number): string {
  return `$${Number(value.toPrecision(3))}`;
}

/**
 * One line of known facts about a model: context window, capabilities and list price.
 */
export const CatalogModelFacts: React.FC<{ model: CatalogModel }> = ({ model }) => (
  <span className="flex items-center gap-2 text-[11px] text-zinc-400">
    {model.deprecated && (
      <span className="rounded border border-amber-200 bg-amber-50 px-1 text-amber-700">Retired</span>
    )}
    {model.context_window && <span title="Context window">{formatWindow(model.context_window)}</span>}
    {model.capabilities.map((cap) => {
      const { icon: Icon, label } = CAPABILITIES[cap];
      return <Icon key={cap} className="h-3 w-3" aria-label={label} />;
    })}
    {model.input !== null && model.output !== null && (
      <span title="List price per million tokens, input / output">
        {formatPrice(model.input)} / {formatPrice(model.output)}
      </span>
    )}
  </span>
);
