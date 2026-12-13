import React, { useState } from "react";
import { FileText, Loader2, RotateCw, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import type { KnowledgeDocument } from "@/types/knowledge";
import { DocumentStatusBadge } from "./DocumentStatusBadge";
import { VisualPagesSummary } from "./VisualPagesSummary";

interface DocumentRowProps {
  document: KnowledgeDocument;
  onRetry: (documentId: string) => Promise<unknown>;
  onDelete: (documentId: string) => Promise<unknown>;
}

const TYPE_LABELS: Record<string, string> = {
  pdf: "PDF",
  markdown: "Markdown",
  odt: "ODT",
  csv: "CSV",
  xlsx: "Excel",
  xls: "Excel (legacy)",
};

/**
 * Formats a byte count for display.
 */
function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/**
 * One uploaded file with its status, error reason and retry / delete actions.
 */
export const DocumentRow: React.FC<DocumentRowProps> = ({ document, onRetry, onDelete }) => {
  const [busy, setBusy] = useState<"retry" | "delete" | null>(null);
  const confirm = useConfirmDialog();
  // [Vision Recovery] After switching to a model that reads images, the pages can be redone
  const hasUndescribedPages =
    document.status === "ready" &&
    document.visual_pages.some((page) => page.vision === "failed" || page.vision === "unavailable");

  const run = async (action: "retry" | "delete") => {
    setBusy(action);
    try {
      await (action === "retry" ? onRetry(document.id) : onDelete(document.id));
    } finally {
      setBusy(null);
    }
  };

  return (
    <li className="flex items-start gap-3 px-3 py-2.5">
      <FileText className="mt-0.5 h-4 w-4 shrink-0 text-zinc-400" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="truncate text-xs font-medium text-zinc-900" title={document.filename}>
            {document.filename}
          </span>
          <DocumentStatusBadge document={document} />
        </div>
        <p className="mt-0.5 text-[12px] text-zinc-500">
          {TYPE_LABELS[document.file_type] ?? document.file_type} · {formatSize(document.size_bytes)}
        </p>
        {document.status !== "pending" && document.status !== "processing" && (
          <VisualPagesSummary pages={document.visual_pages} />
        )}
        {document.status === "failed" && document.error_message && (
          <p className="mt-1 text-[12px] leading-relaxed text-red-600">{document.error_message}</p>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-1">
        {(document.status === "failed" || hasUndescribedPages) && (
          <Button
            variant="ghost"
            size="sm"
            disabled={busy !== null}
            onClick={() => void run("retry")}
            aria-label={`Retry indexing ${document.filename}`}
            title={document.status === "failed" ? "Retry indexing" : "Describe the visual pages again"}
            className="h-7 w-7 p-0 text-zinc-500 hover:text-zinc-900"
          >
            {busy === "retry" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RotateCw className="h-3.5 w-3.5" />}
          </Button>
        )}
        <Button
          variant="ghost"
          size="sm"
          disabled={busy !== null}
          onClick={() =>
            confirm.ask({
              title: `Delete ${document.filename}?`,
              description: "The file and its indexed passages are removed from the agent's knowledge. This cannot be undone.",
              onConfirm: () => run("delete"),
            })
          }
          aria-label={`Delete ${document.filename}`}
          className="h-7 w-7 p-0 text-zinc-500 hover:text-red-600"
        >
          {busy === "delete" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Trash2 className="h-3.5 w-3.5" />}
        </Button>
      </div>
      {confirm.dialog}
    </li>
  );
};
