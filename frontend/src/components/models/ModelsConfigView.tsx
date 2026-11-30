"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Check, Loader2, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toast } from "@/components/ui/toast";
import {
  ModelListManager,
  ProviderCredentials,
  ProviderSelector,
  SUPPORTED_PROVIDERS,
} from "@/components/assistant-config";
import {
  createCustomProviderConfig,
  deleteProviderConfigById,
  listProviderConfigs,
  updateProviderConfigById,
  upsertProviderConfig,
} from "@/lib/api";
import type { WorkspaceProviderConfigDto } from "@/types/agent";

/**
 * Workspace-level Models & Provider Credentials configuration view,
 * supporting multiple named Custom OpenAI-compatible providers.
 */
export const ModelsConfigView: React.FC = () => {
  const [selectedProviderId, setSelectedProviderId] = useState<string>("gemini");
  const [allConfigs, setAllConfigs] = useState<WorkspaceProviderConfigDto[]>([]);
  const [selectedCustomId, setSelectedCustomId] = useState<string | "new">("new");
  const [customName, setCustomName] = useState<string>("");
  const [apiKey, setApiKey] = useState<string>("");
  const [baseUrl, setBaseUrl] = useState<string>("");
  const [models, setModels] = useState<string[]>([]);
  const [activeModel, setActiveModel] = useState<string>("");
  const [newModelInput, setNewModelInput] = useState<string>("");
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isSaving, setIsSaving] = useState<boolean>(false);

  const hydrateFromConfig = useCallback(
    (provId: string, cfg: WorkspaceProviderConfigDto | undefined) => {
      setCustomName(cfg?.custom_name || "");
      setModels(cfg?.models || []);
      setActiveModel(cfg?.models?.[0] || "");
      setApiKey(cfg?.masked_api_key || "");
      setBaseUrl(
        cfg?.base_url ||
          (provId === "openrouter"
            ? "https://openrouter.ai/api/v1"
            : provId === "custom"
              ? "http://localhost:11434/v1"
              : ""),
      );
      setNewModelInput("");
    },
    [],
  );

  const syncSelection = useCallback(
    (provId: string, rows: WorkspaceProviderConfigDto[], preferredCustomId?: string | "new") => {
      if (provId === "custom") {
        const customs = rows.filter((r) => r.provider_id === "custom");
        const target =
          preferredCustomId === "new"
            ? undefined
            : customs.find((c) => c.id === preferredCustomId) || customs[0];
        setSelectedCustomId(target ? target.id : "new");
        hydrateFromConfig("custom", target);
      } else {
        const standard = rows.find((r) => r.provider_id === provId);
        hydrateFromConfig(provId, standard);
      }
    },
    [hydrateFromConfig],
  );

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    listProviderConfigs()
      .then((rows) => {
        if (!active) return;
        setAllConfigs(rows);
        syncSelection(selectedProviderId, rows);
      })
      .catch((err) => {
        if (!active) return;
        const msg = err instanceof Error ? err.message : "Failed to load provider configs.";
        toast.add({ title: "Error", description: msg, variant: "destructive" });
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSelectProvider = (provId: string) => {
    setSelectedProviderId(provId);
    syncSelection(provId, allConfigs);
  };

  const handleSelectCustom = (customId: string | "new") => {
    setSelectedCustomId(customId);
    syncSelection("custom", allConfigs, customId);
  };

  const handleAddModel = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const trimmed = newModelInput.trim();
    if (!trimmed) return;
    if (!models.includes(trimmed)) {
      setModels((prev) => [...prev, trimmed]);
    }
    setActiveModel(trimmed);
    setNewModelInput("");
  };

  const handleRemoveModel = (modelToRemove: string) => {
    const next = models.filter((m) => m !== modelToRemove);
    setModels(next);
    if (activeModel === modelToRemove) {
      setActiveModel(next[0] || "");
    }
  };

  const customConfigs = allConfigs.filter((c) => c.provider_id === "custom");
  const activeConfig =
    selectedProviderId === "custom"
      ? selectedCustomId === "new"
        ? undefined
        : customConfigs.find((c) => c.id === selectedCustomId)
      : allConfigs.find((c) => c.provider_id === selectedProviderId);

  const handleSave = async () => {
    if (selectedProviderId === "custom" && !customName.trim()) {
      toast.add({
        title: "Name required",
        description: "Please enter a name for this custom provider.",
        variant: "destructive",
      });
      return;
    }

    setIsSaving(true);
    try {
      const masked = activeConfig?.masked_api_key;
      const trimmedKey = apiKey.trim();
      let apiKeyToSend: string | undefined = undefined;
      if (trimmedKey !== (masked || "")) {
        if (trimmedKey === "") {
          apiKeyToSend = "";
        } else if (!trimmedKey.includes("•")) {
          apiKeyToSend = trimmedKey;
        }
      }

      const isCustomEndpoint =
        selectedProviderId === "custom" || selectedProviderId === "openrouter";

      let updated: WorkspaceProviderConfigDto;
      if (selectedProviderId === "custom") {
        if (selectedCustomId === "new") {
          updated = await createCustomProviderConfig({
            custom_name: customName.trim(),
            models,
            base_url: baseUrl.trim() || null,
            api_key: apiKeyToSend,
          });
        } else {
          updated = await updateProviderConfigById(selectedCustomId, {
            custom_name: customName.trim(),
            models,
            base_url: baseUrl.trim() || null,
            api_key: apiKeyToSend,
          });
        }
      } else {
        updated = await upsertProviderConfig(selectedProviderId, {
          models,
          base_url: isCustomEndpoint ? baseUrl.trim() || null : null,
          api_key: apiKeyToSend,
        });
      }

      const nextRows = allConfigs.some((c) => c.id === updated.id)
        ? allConfigs.map((c) => (c.id === updated.id ? updated : c))
        : [...allConfigs, updated];
      setAllConfigs(nextRows);
      syncSelection(selectedProviderId, nextRows, selectedProviderId === "custom" ? "new" : updated.id);
      toast.add({
        title: "Provider saved",
        description: `Models and encrypted credentials updated for ${
          updated.custom_name || updated.provider_id
        }.`,
        variant: "success",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to save configuration.";
      toast.add({ title: "Save failed", description: msg, variant: "destructive" });
    } finally {
      setIsSaving(false);
    }
  };

  const handleDeleteCustom = async () => {
    if (selectedProviderId !== "custom" || selectedCustomId === "new") return;
    setIsSaving(true);
    try {
      await deleteProviderConfigById(selectedCustomId);
      const nextRows = allConfigs.filter((c) => c.id !== selectedCustomId);
      setAllConfigs(nextRows);
      syncSelection("custom", nextRows);
      toast.add({
        title: "Custom provider deleted",
        description: "The custom provider configuration has been removed.",
        variant: "success",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to delete custom provider.";
      toast.add({ title: "Delete failed", description: msg, variant: "destructive" });
    } finally {
      setIsSaving(false);
    }
  };

  const currentProviderDef =
    SUPPORTED_PROVIDERS.find((p) => p.id === selectedProviderId) || SUPPORTED_PROVIDERS[0];

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="pb-4 border-b border-zinc-200">
          <h1 className="text-xl sm:text-2xl font-bold text-zinc-900 tracking-tight">
            Models &amp; Providers
          </h1>
          <p className="text-xs text-zinc-500 mt-1">
            Configure LLM provider API keys (encrypted at rest) and available models for your organization.
          </p>
        </div>

        {isLoading ? (
          <div className="flex items-center gap-2 text-xs text-zinc-500 py-4">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>Loading provider configurations...</span>
          </div>
        ) : (
          <>
            <ProviderSelector
              selectedProviderId={selectedProviderId}
              onSelectProvider={handleSelectProvider}
            />

            {selectedProviderId === "custom" && (
              <div className="space-y-3 pb-4 border-b border-zinc-200">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Label className="text-xs font-semibold text-zinc-900">
                    Configured Custom Providers ({customConfigs.length})
                  </Label>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => handleSelectCustom("new")}
                    className="h-7 text-xs gap-1 cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Add Custom Provider</span>
                  </Button>
                </div>

                {customConfigs.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {customConfigs.map((c) => {
                      const active = selectedCustomId === c.id;
                      return (
                        <button
                          key={c.id}
                          type="button"
                          onClick={() => handleSelectCustom(c.id)}
                          className={`px-3 py-1.5 rounded-md border text-xs font-medium transition-colors cursor-pointer ${
                            active
                              ? "border-zinc-900 bg-zinc-900 text-white"
                              : "border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300"
                          }`}
                        >
                          {c.custom_name || "Unnamed Custom"}
                        </button>
                      );
                    })}
                  </div>
                )}

                <div className="flex flex-wrap items-end justify-between gap-3 pt-1">
                  <div className="space-y-1.5 flex-1 min-w-[240px] max-w-md">
                    <Label htmlFor="custom-provider-name" className="text-xs font-medium text-zinc-800">
                      Custom Provider Name
                    </Label>
                    <Input
                      id="custom-provider-name"
                      type="text"
                      value={customName}
                      onChange={(e) => setCustomName(e.target.value)}
                      placeholder="e.g., Ollama Local, vLLM Production"
                      className="h-9 text-xs"
                    />
                  </div>
                  {selectedCustomId !== "new" && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isSaving}
                      onClick={handleDeleteCustom}
                      className="h-9 text-xs text-rose-600 border-rose-200 hover:bg-rose-50 gap-1.5 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>Delete Custom</span>
                    </Button>
                  )}
                </div>
              </div>
            )}

            <ProviderCredentials
              currentProviderDef={currentProviderDef}
              apiKey={apiKey}
              setApiKey={setApiKey}
              baseUrl={baseUrl}
              setBaseUrl={setBaseUrl}
              maskedKey={activeConfig?.masked_api_key || undefined}
              hasApiKey={activeConfig?.has_api_key}
            />

            <ModelListManager
              currentProviderDef={currentProviderDef}
              currentModelList={models}
              activeModel={activeModel}
              newModelInput={newModelInput}
              setNewModelInput={setNewModelInput}
              onSetActiveModel={setActiveModel}
              onAddModel={handleAddModel}
              onRemoveModel={handleRemoveModel}
              onResetProviderModels={() => {
                setModels([]);
                setActiveModel("");
              }}
            />

            <div className="flex justify-end pt-2 pb-10">
              <Button
                type="button"
                size="sm"
                disabled={isSaving}
                onClick={handleSave}
                className="bg-zinc-900 hover:bg-zinc-800 text-white text-xs rounded-md font-medium px-4 py-1.5 gap-1.5 cursor-pointer"
              >
                {isSaving ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin text-white" />
                ) : (
                  <Check className="w-3.5 h-3.5 text-white" />
                )}
                <span>
                  {selectedProviderId === "custom" && selectedCustomId === "new"
                    ? "Create Custom Provider"
                    : "Save Provider"}
                </span>
              </Button>
            </div>
          </>
        )}
      </div>
    </div>
  );
};
