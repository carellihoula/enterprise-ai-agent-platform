"use client";

import React, { useDeferredValue, useMemo, useState } from "react";
import { Search, Shuffle } from "lucide-react";
import type { IconName } from "lucide-react/dynamic";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { AgentAvatar } from "./AgentAvatar";
import { ALL_ICON_NAMES, AVATAR_COLORS, formatAvatar, parseAvatar, type AvatarColor } from "./avatar";
import { ColorSwatches } from "./ColorSwatches";
import { ICON_CATEGORIES } from "./iconCatalog";
import { IconGrid } from "./IconGrid";

// [Performance] Icons load one by one; a search shows the best matches, not hundreds of them
const MAX_RESULTS = 96;

interface AvatarPickerProps {
  value: string;
  onChange: (value: string) => void;
}

/** Rank of a match: the exact name, then names starting with the query, then the rest. */
const matchRank = (name: string, q: string): number => (name === q ? 0 : name.startsWith(q) ? 1 : 2);

/** Icons whose name contains the query, best matches first. */
function searchIcons(query: string): IconName[] {
  const q = query.trim().toLowerCase().replace(/\s+/g, "-");
  if (!q) return [];
  return ALL_ICON_NAMES.filter((name) => name.includes(q)).sort(
    (a, b) => matchRank(a, q) - matchRank(b, q) || a.length - b.length,
  );
}

/**
 * Avatar field of the agent form: a preview tile that opens an icon and color picker.
 */
export const AvatarPicker: React.FC<AvatarPickerProps> = ({ value, onChange }) => {
  const current = parseAvatar(value);
  const [query, setQuery] = useState("");
  const [hovered, setHovered] = useState<IconName | null>(null);
  const deferredQuery = useDeferredValue(query);
  const results = useMemo(() => searchIcons(deferredQuery), [deferredQuery]);

  const setIcon = (icon: IconName) => onChange(formatAvatar({ ...current, icon }));
  const setColor = (color: AvatarColor) => onChange(formatAvatar({ ...current, color }));
  const surprise = () => {
    const pool = ICON_CATEGORIES.flatMap((category) => category.icons);
    const colors = Object.keys(AVATAR_COLORS) as AvatarColor[];
    onChange(
      formatAvatar({
        icon: pool[Math.floor(Math.random() * pool.length)],
        color: colors[Math.floor(Math.random() * colors.length)],
      }),
    );
  };

  return (
    <div className="flex items-center gap-3">
      <Popover onOpenChange={(open) => !open && setQuery("")}>
        <PopoverTrigger asChild>
          <button
            type="button"
            aria-label="Change avatar"
            className="group relative rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-zinc-900 cursor-pointer"
          >
            <AgentAvatar avatar={value} size="lg" className="transition-transform group-hover:scale-105" />
          </button>
        </PopoverTrigger>
        <PopoverContent align="start" className="w-[360px] p-0">
          <div className="space-y-3 border-b border-zinc-100 p-3">
            <div className="relative">
              <Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-400" />
              <Input
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={`Search ${ALL_ICON_NAMES.length.toLocaleString("en-US")} icons`}
                className="h-8 pl-8 text-xs"
              />
            </div>
            <ColorSwatches value={current.color} onChange={setColor} />
          </div>
          <div className="max-h-72 space-y-3 overflow-y-auto p-3">
            {deferredQuery.trim() ? (
              results.length === 0 ? (
                <p className="py-6 text-center text-xs text-zinc-500">No icon matches “{deferredQuery}”.</p>
              ) : (
                <IconGrid icons={results.slice(0, MAX_RESULTS)} selected={current.icon} onSelect={setIcon} onHover={setHovered} />
              )
            ) : (
              ICON_CATEGORIES.map((category) => (
                <section key={category.id} className="space-y-1.5">
                  <h4 className="text-xs font-medium text-zinc-500">{category.label}</h4>
                  <IconGrid icons={category.icons} selected={current.icon} onSelect={setIcon} onHover={setHovered} />
                </section>
              ))
            )}
          </div>
          <div className="flex items-center justify-between border-t border-zinc-100 px-3 py-2 text-xs text-zinc-500">
            <span className="truncate font-mono">{hovered ?? current.icon}</span>
            {results.length > MAX_RESULTS && <span>{results.length - MAX_RESULTS} more, refine the search</span>}
          </div>
        </PopoverContent>
      </Popover>
      <div className="space-y-1">
        <p className="text-xs text-zinc-500">Click the icon to pick another one and its color.</p>
        <Button type="button" variant="outline" size="sm" className="h-7 gap-1.5 text-xs" onClick={surprise}>
          <Shuffle className="h-3.5 w-3.5" /> Surprise me
        </Button>
      </div>
    </div>
  );
};
