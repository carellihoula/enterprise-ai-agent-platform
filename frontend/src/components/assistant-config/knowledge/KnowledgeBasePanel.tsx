import React, { useState } from "react";
import { Loader2, RefreshCw, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { GenericModal } from "@/components/ui/generic-modal";
import { useKnowledgeDocuments } from "@/hooks/useKnowledgeDocuments";
import type {
  EmbeddingOption,
  KnowledgeBase,
  KnowledgeBaseUpdatePayload,
  VisionOption,
} from "@/types/knowledge";
import { DocumentRow } from "./DocumentRow";
import { DocumentUploadZone } from "./DocumentUploadZone";
import { KnowledgeBaseSettings } from "./KnowledgeBaseSettings";
import { RetrievalTester } from "./RetrievalTester";

interface KnowledgeBasePanelProps {
  base: KnowledgeBase;
  agentId: string;
  options: EmbeddingOption[];
  visionOptions: VisionOption[];
  onUpdate: (payload: KnowledgeBaseUpdatePayload) => Promise<unknown>;
  onReindex: () => Promise<unknown>;
  onDelete: () => Promise<unknown>;
}

/**
 * The agent's knowledge base: model and vision settings, files with their indexing status,
 * and a retrieval test.
 */
export const KnowledgeBasePanel: React.FC<KnowledgeBasePanelProps> = ({
  base,
  agentId,
  options,
  visionOptions,
  onUpdate,
  onReindex,
  onDelete,
}) => {
  const { documents, isLoading, error, upload, retry, remove } = useKnowledgeDocuments(base.id, agentId);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState<"reindex" | "delete" | null>(null);
  const hasReadyDocument = documents.some((doc) => doc.status === "ready");

  const run = async (action: "reindex" | "delete") => {
    setBusy(action);
    try {
      await (action === "reindex" ? onReindex() : onDelete());
    } finally {
      setBusy(null);
      setConfirmDelete(false);
    }
  };

  return (
    <div className="space-y-4 rounded-md border border-zinc-200 p-4">
      <KnowledgeBaseSettings
        base={base}
        agentId={agentId}
        options={options}
        visionOptions={visionOptions}
        documentCount={documents.length}
        onUpdate={onUpdate}
      />

      <DocumentUploadZone onUpload={upload} />

      {error && <p className="text-[11px] text-red-600">{error}</p>}
      {isLoading ? (
        <div className="flex justify-center py-4">
          <Loader2 className="h-4 w-4 animate-spin text-zinc-400" />
        </div>
      ) : (
        documents.length > 0 && (
          <ul className="divide-y divide-zinc-100 rounded-md border border-zinc-200">
            {documents.map((doc) => (
              <DocumentRow key={doc.id} document={doc} onRetry={retry} onDelete={remove} />
            ))}
          </ul>
        )
      )}

      <div className="space-y-2 border-t border-zinc-100 pt-4">
        <p className="text-xs font-medium text-zinc-800">Test retrieval</p>
        <RetrievalTester kbId={base.id} disabled={!hasReadyDocument} />
      </div>

      <div className="flex flex-wrap justify-end gap-1.5 border-t border-zinc-100 pt-4">
        <Button
          variant="outline"
          size="sm"
          disabled={busy !== null || documents.length === 0}
          onClick={() => void run("reindex")}
          className="h-7 gap-1.5 text-[11px]"
        >
          {busy === "reindex" ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />}
          Reindex all files
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={busy !== null}
          onClick={() => setConfirmDelete(true)}
          className="h-7 gap-1.5 text-[11px] text-red-600 hover:text-red-700"
        >
          <Trash2 className="h-3 w-3" />
          Remove all files
        </Button>
      </div>

      <GenericModal
        isOpen={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title="Remove the agent's files"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setConfirmDelete(false)} className="text-xs">
              Cancel
            </Button>
            <Button
              size="sm"
              disabled={busy === "delete"}
              onClick={() => void run("delete")}
              className="gap-1.5 bg-red-600 text-xs text-white hover:bg-red-700"
            >
              {busy === "delete" && <Loader2 className="h-3 w-3 animate-spin" />}
              Remove permanently
            </Button>
          </div>
        }
      >
        <p className="text-xs leading-relaxed text-zinc-600">
          The {documents.length} file(s) of this agent and their index will be permanently deleted.
          The agent will no longer find this content.
        </p>
      </GenericModal>
    </div>
  );
};
