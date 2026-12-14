import React from "react";
import { Info } from "lucide-react";

/**
 * Says where pre-filled prices come from, since a company's negotiated price may differ.
 */
export const CatalogPriceNote: React.FC = () => (
  <p className="flex items-start gap-1.5 rounded-md border border-zinc-200 bg-zinc-50 p-2 text-[11px] leading-relaxed text-zinc-600">
    <Info className="mt-0.5 h-3 w-3 shrink-0 text-zinc-400" />
    <span>
      Pre-filled with the provider&apos;s list price from the LiteLLM catalog. Change it if your
      contract has other prices; nothing applies until you save.
    </span>
  </p>
);
