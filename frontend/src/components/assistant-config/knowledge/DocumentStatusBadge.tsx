import React from "react";
import { AlertCircle, CheckCircle2, Clock, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { KnowledgeDocument } from "@/types/knowledge";

interface DocumentStatusBadgeProps {
  document: KnowledgeDocument;
}

const STYLES = {
  pending: "bg-zinc-100 text-zinc-600",
  processing: "bg-sky-50 text-sky-700",
  ready: "bg-emerald-50 text-emerald-700",
  failed: "bg-red-50 text-red-700",
} as const;

/**
 * Compact indexing status of a document (queued, indexing, ready with chunk count, failed).
 */
export const DocumentStatusBadge: React.FC<DocumentStatusBadgeProps> = ({ document }) => {
  const { status } = document;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium",
        STYLES[status],
      )}
    >
      {status === "pending" && <Clock className="h-3 w-3" />}
      {status === "processing" && <Loader2 className="h-3 w-3 animate-spin" />}
      {status === "ready" && <CheckCircle2 className="h-3 w-3" />}
      {status === "failed" && <AlertCircle className="h-3 w-3" />}
      {status === "pending" && "Queued"}
      {status === "processing" && "Indexing"}
      {status === "ready" && `${document.chunk_count} chunks`}
      {status === "failed" && "Failed"}
    </span>
  );
};
