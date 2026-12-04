import React, { useState } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { GenericModal } from "@/components/ui/generic-modal";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import type { EmbeddingOption, KnowledgeBase, KnowledgeBaseUpdatePayload } from "@/types/knowledge";

interface KnowledgeBaseSettingsProps {
  base: KnowledgeBase;
  options: EmbeddingOption[];
  documentCount: number;
  onUpdate: (payload: KnowledgeBaseUpdatePayload) => Promise<unknown>;
}

/**
 * Embedding model and vision switch of an agent's knowledge base.
 * Changing the model asks for confirmation because every file is indexed again.
 */
export const KnowledgeBaseSettings: React.FC<KnowledgeBaseSettingsProps> = ({
  base,
  options,
  documentCount,
  onUpdate,
}) => {
  const [pendingValue, setPendingValue] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const pending = options.find((option) => option.value === pendingValue);
  const currentValue = `${base.embedding_provider_config_id ?? ""}::${base.embedding_model}`;
  const choiceFor = (option: EmbeddingOption): KnowledgeBaseUpdatePayload => ({
    provider_config_id: option.configId,
    embedding_model: option.model,
  });

  const save = async (payload: KnowledgeBaseUpdatePayload) => {
    setIsSaving(true);
    try {
      await onUpdate(payload);
    } finally {
      setIsSaving(false);
      setPendingValue(null);
    }
  };

  const chooseModel = (value: string) => {
    const option = options.find((item) => item.value === value);
    if (!option || value === currentValue) return;
    if (documentCount === 0) void save(choiceFor(option));
    else setPendingValue(value);
  };

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <div className="space-y-1.5">
        <Label className="text-xs text-zinc-700">Embedding model</Label>
        <Select value={currentValue} onValueChange={chooseModel} disabled={isSaving}>
          <SelectTrigger className="h-8 text-xs [&>span]:truncate">
            <SelectValue placeholder={base.embedding_model} />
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
        <p className="font-mono text-[11px] text-zinc-500">
          {base.embedding_provider} · {base.embedding_model} · {base.embedding_dim}d
        </p>
      </div>
      <div className="space-y-1.5">
        <Label className="text-xs text-zinc-700">Charts &amp; scanned pages</Label>
        <div className="flex items-center gap-2">
          <Switch
            checked={base.vision_enabled && base.vision_available}
            disabled={!base.vision_available || isSaving}
            onCheckedChange={(checked) => void save({ vision_enabled: checked })}
            aria-label="Describe charts and scanned pages"
          />
          <span className="text-[11px] text-zinc-600">
            {base.vision_available
              ? "Describe them with the workspace vision model"
              : "No vision model in Knowledge (RAG): text only"}
          </span>
        </div>
        {!base.embedding_provider_config_id && (
          <p className="text-[11px] text-red-600">
            Its provider was removed from Models: pick another embedding model.
          </p>
        )}
        {base.vision_available && documentCount > 0 && (
          <p className="text-[11px] text-zinc-500">Applies to new files; reindex to apply it to all.</p>
        )}
      </div>

      <GenericModal
        isOpen={pending !== undefined}
        onClose={() => setPendingValue(null)}
        title="Change the embedding model"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setPendingValue(null)} className="text-xs">
              Cancel
            </Button>
            <Button
              size="sm"
              disabled={isSaving}
              onClick={() => pending && void save(choiceFor(pending))}
              className="gap-1.5 bg-zinc-900 text-xs text-white hover:bg-zinc-800"
            >
              {isSaving && <Loader2 className="h-3 w-3 animate-spin" />}
              Change and reindex
            </Button>
          </div>
        }
      >
        <p className="text-xs leading-relaxed text-zinc-600">
          Vectors from two models cannot be compared, so the {documentCount} file(s) of this agent
          will be indexed again with <span className="font-medium">{pending?.label}</span>. Search
          is incomplete until it finishes.
        </p>
      </GenericModal>
    </div>
  );
};
