"use client";

import React, { useMemo, useState } from "react";
import { Search, X, type LucideIcon } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { ToolPickerList, type ToolPickerItem } from "./ToolPickerList";

interface ToolPickerSectionProps {
  icon: LucideIcon;
  title: string;
  items: ToolPickerItem[];
  selected: Set<string>;
  searchPlaceholder: string;
  /** Shown instead of the picker when the catalog is empty. */
  emptyCatalogMessage: string;
  onToggle: (item: ToolPickerItem) => void;
}

/**
 * Catalog picker: a search field, the selected entries as removable chips, and a list that
 * opens on search or on "Browse all".
 */
export const ToolPickerSection: React.FC<ToolPickerSectionProps> = ({
  icon: Icon,
  title,
  items,
  selected,
  searchPlaceholder,
  emptyCatalogMessage,
  onToggle,
}) => {
  const [search, setSearch] = useState("");
  const [showAll, setShowAll] = useState(false);
  const query = search.trim().toLowerCase();

  const filtered = useMemo(
    () =>
      query
        ? items.filter((item) =>
            [item.name, item.description, item.badge ?? ""].some((text) =>
              text.toLowerCase().includes(query),
            ),
          )
        : items,
    [items, query],
  );
  // [Stale Selections] A tool removed from the catalog stays removable from the agent
  const selectedNames = [...selected];

  const pick = (item: ToolPickerItem) => {
    onToggle(item);
    if (query) setSearch("");
  };

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-700">
          <Icon className="h-3.5 w-3.5 text-zinc-500" />
          <span>{title}</span>
          <Badge variant="secondary" className="text-[10px]">
            {selected.size}/{items.length}
          </Badge>
        </div>
        {items.length > 0 && (
          <button
            type="button"
            onClick={() => setShowAll((prev) => !prev)}
            className="cursor-pointer rounded px-2 py-1 text-xs font-medium text-zinc-600 underline hover:bg-zinc-100 hover:text-zinc-900"
          >
            {showAll ? "Hide catalog" : `Browse all (${items.length})`}
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <p className="rounded-lg border border-dashed border-zinc-200 p-3 text-xs text-zinc-500">
          {emptyCatalogMessage}
        </p>
      ) : (
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-zinc-400" />
          <Input
            type="text"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={searchPlaceholder}
            className="h-8 pl-8 text-xs"
          />
        </div>
      )}

      {selectedNames.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {selectedNames.map((name) => (
            <Badge
              key={name}
              variant="secondary"
              className="gap-1 pr-1.5 font-mono text-[11px] font-medium"
            >
              <span>{name}</span>
              <button
                type="button"
                onClick={() => onToggle({ name, description: "" })}
                aria-label={`Remove ${name}`}
                className="cursor-pointer rounded-full p-0.5 hover:bg-zinc-300/70"
              >
                <X className="h-3 w-3" />
              </button>
            </Badge>
          ))}
        </div>
      )}

      {items.length > 0 && (query.length > 0 || showAll) && (
        <ToolPickerList
          items={filtered}
          selected={selected}
          emptyMessage="Nothing matches your search."
          onToggle={pick}
        />
      )}
    </div>
  );
};
