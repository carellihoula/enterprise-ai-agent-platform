import React from "react";
import { ScanEye } from "lucide-react";
import type { VisualPage, VisualSignal } from "@/types/knowledge";

interface VisualPagesSummaryProps {
  pages: VisualPage[];
}

const SIGNAL_LABELS: Record<VisualSignal, string> = {
  images: "image",
  vector_graphics: "chart",
  table: "table",
  scanned: "scanned",
};

/**
 * Lists the PDF pages flagged for the vision model and the signals that flagged them.
 */
export const VisualPagesSummary: React.FC<VisualPagesSummaryProps> = ({ pages }) => {
  if (pages.length === 0) return null;
  const skipped = pages.filter((page) => page.skipped).length;
  const described = pages.filter((page) => page.vision === "described" || page.vision === "cached").length;
  const failed = pages.filter((page) => page.vision === "failed").length;
  const unavailable = pages.some((page) => page.vision === "unavailable");
  const reason = pages.find((page) => page.vision_error)?.vision_error;
  return (
    <div className="mt-1 flex items-start gap-1.5 text-[11px] text-zinc-500">
      <ScanEye className="mt-0.5 h-3 w-3 shrink-0" />
      <p className="leading-relaxed">
        {pages.length} visual page{pages.length > 1 ? "s" : ""}:{" "}
        {pages
          .map(
            (page) =>
              `p.${page.page} (${page.signals.map((signal) => SIGNAL_LABELS[signal] ?? signal).join(", ")})`,
          )
          .join(" · ")}
        {skipped > 0 && ` — ${skipped} over the per-document limit`}
        {described > 0 && <span className="text-emerald-700"> — {described} described</span>}
        {failed > 0 && <span className="text-red-600"> — {failed} could not be described</span>}
        {unavailable && <span className="text-amber-700"> — vision model unavailable</span>}
        {reason && <span className="block text-red-600">{reason}</span>}
      </p>
    </div>
  );
};
