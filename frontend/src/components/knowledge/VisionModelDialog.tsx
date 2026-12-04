import React, { useState } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { GenericModal } from "@/components/ui/generic-modal";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { WorkspaceProviderConfigDto } from "@/types/agent";
import type { ModelCredentialsInput, VisionConfig, VisionConfigPayload } from "@/types/knowledge";
import { CredentialFields } from "./CredentialFields";
import { VISION_PROVIDERS, normalizeProviderId, reusableConfigs } from "./providerCatalog";

interface VisionModelDialogProps {
  current: VisionConfig | null;
  configs: WorkspaceProviderConfigDto[];
  onClose: () => void;
  onSave: (payload: VisionConfigPayload) => Promise<unknown>;
}

/**
 * Chooses the vision model; the server checks that it reads a test image before saving.
 */
export const VisionModelDialog: React.FC<VisionModelDialogProps> = ({
  current,
  configs,
  onClose,
  onSave,
}) => {
  const [providerId, setProviderId] = useState(current?.provider_id ?? "openai");
  const provider = VISION_PROVIDERS.find((item) => item.id === providerId) ?? VISION_PROVIDERS[0];
  const reusable = reusableConfigs(configs, provider);
  const [model, setModel] = useState(current?.model ?? "");
  const [credentials, setCredentials] = useState<ModelCredentialsInput>(() => ({
    credential_source: current ? current.credential_source : reusable.length ? "models" : "own",
    provider_config_id: current?.provider_config_id ?? reusable[0]?.id ?? null,
    base_url: current?.base_url ?? "",
    api_key: "",
  }));
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  // [Suggestions] Chat models already configured in Models for this provider
  const suggestions = Array.from(
    new Set(
      configs
        .filter((config) => normalizeProviderId(config.provider_id) === providerId)
        .flatMap((config) => config.models),
    ),
  );

  const selectProvider = (id: string) => {
    const next = VISION_PROVIDERS.find((item) => item.id === id) ?? VISION_PROVIDERS[0];
    const nextReusable = reusableConfigs(configs, next);
    setProviderId(id);
    setModel("");
    setCredentials({
      credential_source: nextReusable.length ? "models" : "own",
      provider_config_id: nextReusable[0]?.id ?? null,
      base_url: "",
      api_key: "",
    });
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setIsSaving(true);
    const source = reusable.length ? credentials.credential_source : "own";
    try {
      await onSave({
        provider_id: providerId,
        model: model.trim(),
        credential_source: source,
        provider_config_id: source === "models" ? credentials.provider_config_id : null,
        api_key: source === "own" && credentials.api_key ? credentials.api_key : undefined,
        base_url: source === "own" ? credentials.base_url || null : null,
      });
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "The vision model could not be saved.");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <GenericModal
      isOpen
      onClose={onClose}
      title="Vision model"
      description="Describes charts, tables and scanned pages of PDF files. It is tested on an image before it is saved."
      maxWidthClassName="max-w-lg"
    >
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label className="text-xs text-zinc-700">Provider</Label>
            <Select value={providerId} onValueChange={selectProvider}>
              <SelectTrigger className="h-8 text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {VISION_PROVIDERS.map((item) => (
                  <SelectItem key={item.id} value={item.id}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="vision-model-name" className="text-xs text-zinc-700">
              Model (must read images)
            </Label>
            <Input
              id="vision-model-name"
              list="vision-model-suggestions"
              value={model}
              placeholder="e.g. gpt-4o-mini"
              onChange={(event) => setModel(event.target.value)}
              className="h-8 font-mono text-xs"
            />
            <datalist id="vision-model-suggestions">
              {suggestions.map((suggestion) => (
                <option key={suggestion} value={suggestion} />
              ))}
            </datalist>
          </div>
        </div>

        <CredentialFields
          provider={provider}
          reusable={reusable}
          value={credentials}
          onChange={setCredentials}
          hasStoredKey={Boolean(current?.has_own_key && current.provider_id === providerId)}
        />

        {error && <p className="text-[11px] leading-relaxed text-red-600">{error}</p>}

        <div className="flex justify-end gap-2 pt-1">
          <Button type="button" variant="outline" size="sm" onClick={onClose} className="h-8 text-xs">
            Cancel
          </Button>
          <Button
            type="submit"
            size="sm"
            disabled={isSaving || !model.trim()}
            className="h-8 gap-1.5 bg-zinc-900 text-xs text-white hover:bg-zinc-800"
          >
            {isSaving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {isSaving ? "Testing on an image…" : "Test and save"}
          </Button>
        </div>
      </form>
    </GenericModal>
  );
};
