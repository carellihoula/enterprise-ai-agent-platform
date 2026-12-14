"use client";

import React, { useMemo, useState } from "react";
import { Command as CommandPrimitive } from "cmdk";
import { Plus } from "lucide-react";
import { Command, CommandItem, CommandList } from "@/components/ui/command";
import { useModelCatalog } from "@/hooks/useModelCatalog";
import type { CatalogModel } from "@/types/modelCatalog";
import { CatalogModelFacts } from "./CatalogModelFacts";

interface ModelNameInputProps {
  providerId: string;
  value: string;
  onChange: (value: string) => void;
  /** Called with the chosen name, a suggestion or the typed text. */
  onPick: (name: string) => void;
  /** Names already added, left out of the suggestions. */
  exclude: string[];
  placeholder?: string;
}

const MAX_SUGGESTIONS = 40;

/** Exact match first, then names starting with the text, then the rest. */
function rank(model: CatalogModel, query: string): number {
  const name = model.model.toLowerCase();
  if (name === query) return 0;
  return name.startsWith(query) ? 1 : 2;
}

/**
 * Model name field that suggests known models of the provider while accepting any name,
 * since self-hosted and fine-tuned models have names no catalog knows.
 */
export const ModelNameInput: React.FC<ModelNameInputProps> = ({
  providerId,
  value,
  onChange,
  onPick,
  exclude,
  placeholder = "Search or type a model ID...",
}) => {
  const [open, setOpen] = useState(false);
  const { data } = useModelCatalog(providerId);
  const query = value.trim().toLowerCase();

  const matches = useMemo(
    () =>
      (data?.models ?? [])
        .filter((m) => !exclude.includes(m.model) && m.model.toLowerCase().includes(query))
        .sort((a, b) => rank(a, query) - rank(b, query))
        .slice(0, MAX_SUGGESTIONS),
    [data, exclude, query],
  );
  const typedIsKnown = matches.some((m) => m.model.toLowerCase() === query);
  const showList = open && (matches.length > 0 || query.length > 0);

  const pick = (name: string) => {
    onPick(name);
    setOpen(false);
  };

  return (
    // [Free Text] Filtering is ours: cmdk would hide the "Add" row for names it cannot match
    <Command shouldFilter={false} loop className="relative flex-1 overflow-visible bg-transparent">
      <CommandPrimitive.Input
        value={value}
        onValueChange={(next) => {
          onChange(next);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
        placeholder={placeholder}
        className="w-full px-3 py-1.5 text-xs font-mono bg-white border border-zinc-300 rounded-md focus:outline-none focus:border-zinc-900 focus:ring-1 focus:ring-zinc-900 transition-colors"
      />
      {showList && (
        // [Click Through] Keep focus in the input so a click on a row is not lost to blur
        <div
          className="absolute top-full z-30 mt-1 w-full rounded-md border border-zinc-200 bg-white shadow-md"
          onMouseDown={(e) => e.preventDefault()}
        >
          <CommandList>
            {query && !typedIsKnown && (
              <CommandItem value="__typed__" onSelect={() => pick(value.trim())}>
                <Plus className="h-3.5 w-3.5 text-zinc-400" />
                <span>
                  Add <span className="font-mono">{value.trim()}</span>
                </span>
              </CommandItem>
            )}
            {matches.map((m) => (
              <CommandItem key={m.model} value={m.model} onSelect={() => pick(m.model)}>
                <span className="truncate font-mono">{m.model}</span>
                <span className="ml-auto shrink-0">
                  <CatalogModelFacts model={m} />
                </span>
              </CommandItem>
            ))}
          </CommandList>
          {data && data.models.length > 0 && (
            <p className="border-t border-zinc-100 px-3 py-1.5 text-[11px] text-zinc-400">
              Suggestions from the LiteLLM catalog ({data.info.updated_at}). Any model name works.
            </p>
          )}
        </div>
      )}
    </Command>
  );
};
