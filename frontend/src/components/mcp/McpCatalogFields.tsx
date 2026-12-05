"use client";

import React from "react";
import { Globe, Package, WifiOff } from "lucide-react";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { McpCatalogServerDto, McpServerFormState, McpValidationErrors } from "@/types/mcp";

export interface McpCatalogFieldsProps {
  server: McpServerFormState;
  catalog: McpCatalogServerDto[];
  errors: McpValidationErrors;
  onUpdate: (patch: Partial<McpServerFormState>) => void;
}

/**
 * Local server picked from the platform catalog: approved servers installed at a pinned
 * version in the sandbox image. The platform runs the command; nothing is typed by the user.
 */
export const McpCatalogFields: React.FC<McpCatalogFieldsProps> = ({
  server,
  catalog,
  errors,
  onUpdate,
}) => {
  const selectedId = typeof server.extra.catalog_id === "string" ? server.extra.catalog_id : "";
  const selected = catalog.find((entry) => entry.id === selectedId);

  const choose = (id: string) => {
    const entry = catalog.find((item) => item.id === id);
    if (!entry) return;
    // [Platform Command] The server replaces command and args with the catalog's pinned ones
    onUpdate({
      extra: { ...server.extra, catalog_id: entry.id },
      command: "",
      args: [],
      env: [],
    });
  };

  return (
    <section className="py-4 border-b border-zinc-100 space-y-3">
      <div className="space-y-1.5">
        <Label className="text-xs font-semibold text-zinc-800">Server from the catalog</Label>
        <Select value={selectedId} onValueChange={choose}>
          <SelectTrigger className="h-9 text-xs" aria-label="Catalog server">
            <SelectValue placeholder="Choose an approved server..." />
          </SelectTrigger>
          <SelectContent>
            {catalog.map((entry) => (
              <SelectItem key={entry.id} value={entry.id}>
                {entry.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <p className="text-[11px] text-zinc-500">
          Approved servers, installed at a fixed version by the platform. Custom commands are not
          available on this platform.
        </p>
        {errors.command && !selected && (
          <p className="text-[11px] text-red-600">Choose a server from the catalog.</p>
        )}
      </div>

      {selected && (
        <div className="rounded-lg border border-zinc-200 bg-zinc-50/60 p-3 space-y-2">
          <p className="text-xs text-zinc-700">{selected.description}</p>
          <div className="flex flex-wrap items-center gap-3 text-[11px] text-zinc-500">
            <span className="flex items-center gap-1 font-mono">
              <Package className="h-3 w-3" />
              {selected.package}
            </span>
            <span className="flex items-center gap-1">
              {selected.needs_network ? (
                <>
                  <Globe className="h-3 w-3" />
                  Internet access (private networks blocked)
                </>
              ) : (
                <>
                  <WifiOff className="h-3 w-3" />
                  Runs offline
                </>
              )}
            </span>
          </div>
        </div>
      )}
    </section>
  );
};
