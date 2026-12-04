import React, { useState } from "react";
import { Loader2, ScanEye } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useVisionConfig } from "@/hooks/useKnowledgeSettings";
import type { WorkspaceProviderConfigDto } from "@/types/agent";
import { VisionModelDialog } from "./VisionModelDialog";
import { providerLabel } from "./providerCatalog";

interface VisionModelSectionProps {
  configs: WorkspaceProviderConfigDto[];
}

/**
 * Workspace vision model used to read charts and scanned pages, or text only when unset.
 */
export const VisionModelSection: React.FC<VisionModelSectionProps> = ({ configs }) => {
  const { vision, isLoading, saveVision, clearVision } = useVisionConfig();
  const [isEditing, setIsEditing] = useState(false);
  const [isClearing, setIsClearing] = useState(false);

  const turnOff = async () => {
    setIsClearing(true);
    try {
      await clearVision();
    } finally {
      setIsClearing(false);
    }
  };

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-sm font-semibold tracking-tight text-zinc-900">Vision model</h2>
        <p className="mt-0.5 text-xs text-zinc-500">
          Reads charts, diagrams and scanned pages of PDF files while they are indexed. Only pages
          detected as visual are sent, each page once. Agents then receive the descriptions as
          text, whatever their own chat model.
        </p>
      </div>

      {isLoading ? (
        <Loader2 className="h-4 w-4 animate-spin text-zinc-400" />
      ) : (
        <div className="flex flex-wrap items-center gap-3 rounded-md border border-zinc-200 px-4 py-3">
          <ScanEye className="h-4 w-4 text-zinc-400" />
          <div className="min-w-0 flex-1">
            {vision ? (
              <>
                <p className="text-xs font-medium text-zinc-900">
                  {providerLabel(vision.provider_id)} · <span className="font-mono">{vision.model}</span>
                </p>
                <p className="mt-0.5 text-[11px] text-zinc-500">
                  {vision.credential_source === "models"
                    ? `Key from Models (${vision.provider_config_label ?? "provider"})`
                    : "Own key"}
                </p>
              </>
            ) : (
              <>
                <p className="text-xs font-medium text-zinc-900">Text only</p>
                <p className="mt-0.5 text-[11px] text-zinc-500">
                  Charts are skipped and fully scanned PDF files cannot be read.
                </p>
              </>
            )}
          </div>
          <Button
            size="sm"
            variant="outline"
            onClick={() => setIsEditing(true)}
            className="h-7 text-[11px]"
          >
            {vision ? "Change" : "Choose a vision model"}
          </Button>
          {vision && (
            <Button
              size="sm"
              variant="outline"
              disabled={isClearing}
              onClick={() => void turnOff()}
              className="h-7 gap-1.5 text-[11px]"
            >
              {isClearing && <Loader2 className="h-3 w-3 animate-spin" />}
              Turn off
            </Button>
          )}
        </div>
      )}

      {isEditing && (
        <VisionModelDialog
          current={vision}
          configs={configs}
          onClose={() => setIsEditing(false)}
          onSave={saveVision}
        />
      )}
    </section>
  );
};
