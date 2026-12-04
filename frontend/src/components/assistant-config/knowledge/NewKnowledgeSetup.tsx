import React, { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Settings2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useAuth } from "@/contexts/AuthContext";
import { uploadKnowledgeDocument } from "@/lib/knowledgeApi";
import { queryKeys } from "@/lib/queryKeys";
import type {
  EmbeddingOption,
  KnowledgeBase,
  KnowledgeBaseCreatePayload,
  KnowledgeUploadResult,
} from "@/types/knowledge";
import { DocumentUploadZone } from "./DocumentUploadZone";

interface NewKnowledgeSetupProps {
  agentId: string;
  options: EmbeddingOption[];
  visionAvailable: boolean;
  onCreateBase: (payload: KnowledgeBaseCreatePayload) => Promise<KnowledgeBase>;
  onOpenModelsConfig?: () => void;
}

/**
 * First files of an agent: pick an embedding model and drop files right away. The knowledge
 * base is created with that model on the first upload, so no separate "enable" step is needed.
 */
export const NewKnowledgeSetup: React.FC<NewKnowledgeSetupProps> = ({
  agentId,
  options,
  visionAvailable,
  onCreateBase,
  onOpenModelsConfig,
}) => {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  const [value, setValue] = useState<string | null>(null);
  const [visionEnabled, setVisionEnabled] = useState(true);
  // [Single Creation] Files dropped together must share one knowledge base
  const baseRef = useRef<Promise<KnowledgeBase> | null>(null);
  const selected = options.find((option) => option.value === value) ?? options[0];

  if (options.length === 0) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-md border border-dashed border-zinc-300 px-4 py-6 text-center">
        <p className="text-xs text-zinc-600">
          Add an embedding model to a provider in Models first, then come back to attach files.
        </p>
        {onOpenModelsConfig && (
          <Button size="sm" variant="outline" onClick={onOpenModelsConfig} className="h-8 gap-1.5 text-xs">
            <Settings2 className="h-3.5 w-3.5" />
            Open Models
          </Button>
        )}
      </div>
    );
  }

  const upload = async (file: File): Promise<KnowledgeUploadResult> => {
    if (!baseRef.current) {
      baseRef.current = onCreateBase({
        agent_id: agentId,
        provider_config_id: selected.configId,
        embedding_model: selected.model,
        vision_enabled: visionAvailable && visionEnabled,
      }).catch((err: unknown) => {
        baseRef.current = null;
        throw err;
      });
    }
    const base = await baseRef.current;
    const result = await uploadKnowledgeDocument(base.id, file);
    void queryClient.invalidateQueries({
      queryKey: queryKeys.knowledgeDocuments(activeWorkspaceId, base.id),
    });
    return result;
  };

  return (
    <div className="space-y-4 rounded-md border border-zinc-200 p-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label className="text-xs text-zinc-700">Embedding model</Label>
          <Select value={selected?.value} onValueChange={setValue}>
            <SelectTrigger className="h-8 text-xs [&>span]:truncate">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {options.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                  <span className="ml-1 font-mono text-zinc-400">{option.dimension}d</span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="text-[11px] text-zinc-500">
            Independent from the agent&apos;s chat model. Files are indexed and searched with it.
          </p>
        </div>
        <div className="space-y-1.5">
          <Label className="text-xs text-zinc-700">Charts &amp; scanned pages</Label>
          <div className="flex items-center gap-2">
            <Switch
              checked={visionAvailable && visionEnabled}
              disabled={!visionAvailable}
              onCheckedChange={setVisionEnabled}
              aria-label="Describe charts and scanned pages"
            />
            <span className="text-[11px] text-zinc-600">
              {visionAvailable ? "Describe them with the vision model" : "No vision model: text only"}
            </span>
          </div>
        </div>
      </div>

      <DocumentUploadZone onUpload={upload} />
    </div>
  );
};
