"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { queryKeys } from "@/lib/queryKeys";
import { useViewState } from "@/lib/viewStateStore";
import { Activity, AlertCircle, Check, CheckCircle2, ChevronLeft, Loader2, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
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
  testProviderConnection,
  updateProviderConfigById,
  upsertProviderConfig,
} from "@/lib/api";
import type { WorkspaceProviderConfigDto } from "@/types/agent";
import { CustomHeadersEditor, HeaderEntry } from "./CustomHeadersEditor";
import {
  DEFAULT_EMBEDDING_MODELS,
  EMBEDDING_PROVIDER_IDS,
  EmbeddingModelsManager,
} from "./EmbeddingModelsManager";

interface ModelsConfigViewProps {
  onBackToAgentConfig?: () => void;
}

const NO_CONFIGS: WorkspaceProviderConfigDto[] = [];

/**
 * Workspace-level Models & Provider Credentials configuration view,
 * supporting multiple named Custom OpenAI-compatible providers and enterprise gateways.
 */
export const ModelsConfigView: React.FC<ModelsConfigViewProps> = ({ onBackToAgentConfig }) => {
  const { activeWorkspaceId } = useAuth();
  const queryClient = useQueryClient();
  // [Navigation] The selected provider tab survives leaving the page
  const [selectedProviderId, setSelectedProviderId] = useViewState<string>(
    `models:${activeWorkspaceId}:provider`,
    "gemini",
  );
  const configsQuery = useQuery({
    queryKey: queryKeys.providerConfigs(activeWorkspaceId),
    queryFn: listProviderConfigs,
    enabled: activeWorkspaceId !== null,
  });
  const allConfigs = configsQuery.data ?? NO_CONFIGS;
  const isLoading = configsQuery.isLoading;
  const setAllConfigs = (rows: WorkspaceProviderConfigDto[]) => {
    queryClient.setQueryData(queryKeys.providerConfigs(activeWorkspaceId), rows);
    // [Consistency] The price form lists configured providers and their models
    void queryClient.invalidateQueries({ queryKey: queryKeys.pricing(activeWorkspaceId) });
  };
  const [selectedCustomId, setSelectedCustomId] = useState<string | "new">("new");
  const [customName, setCustomName] = useState<string>("");
  const [apiKey, setApiKey] = useState<string>("");
  const [baseUrl, setBaseUrl] = useState<string>("");
  const [models, setModels] = useState<string[]>([]);
  const [embeddingModels, setEmbeddingModels] = useState<string[]>([]);
  const [activeModel, setActiveModel] = useState<string>("");
  const [newModelInput, setNewModelInput] = useState<string>("");
  const [pendingHeaders, setPendingHeaders] = useState<HeaderEntry[]>([]);
  const [clearSavedHeaders, setClearSavedHeaders] = useState<boolean>(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [isSaving, setIsSaving] = useState<boolean>(false);
  const [isTesting, setIsTesting] = useState<boolean>(false);

  const hydrateFromConfig = useCallback(
    (provId: string, cfg: WorkspaceProviderConfigDto | undefined) => {
      setCustomName(cfg?.custom_name || "");
      setModels(cfg?.models || []);
      // [Defaults] A provider not configured yet starts with its usual embedding models
      setEmbeddingModels(
        cfg ? cfg.embedding_models.map((entry) => entry.name) : DEFAULT_EMBEDDING_MODELS[provId] ?? [],
      );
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
      setPendingHeaders([]);
      setClearSavedHeaders(false);
      setTestResult(null);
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

  // [Hydration] Fill the form once per visit, as soon as cached or fresh configs are available;
  // later background refreshes must not overwrite edits in progress
  const hydratedRef = useRef(false);
  useEffect(() => {
    if (hydratedRef.current || !configsQuery.data) return;
    hydratedRef.current = true;
    syncSelection(selectedProviderId, configsQuery.data);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [configsQuery.data]);

  useEffect(() => {
    if (!configsQuery.error) return;
    const msg =
      configsQuery.error instanceof Error
        ? configsQuery.error.message
        : "Failed to load provider configs.";
    toast.add({ title: "Error", description: msg, variant: "destructive" });
  }, [configsQuery.error]);

  const handleSelectProvider = (provId: string) => {
    setSelectedProviderId(provId);
    syncSelection(provId, allConfigs);
  };

  const handleSelectCustom = (customId: string | "new") => {
    setSelectedCustomId(customId);
    syncSelection("custom", allConfigs, customId);
  };

  const addModel = (name: string) => {
    const trimmed = name.trim();
    if (!trimmed) return;
    if (!models.includes(trimmed)) {
      setModels((prev) => [...prev, trimmed]);
    }
    setActiveModel(trimmed);
    setNewModelInput("");
  };

  const handleAddModel = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    addModel(newModelInput);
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

  const buildPendingKey = (): string | undefined => {
    const masked = activeConfig?.masked_api_key;
    const trimmedKey = apiKey.trim();
    if (trimmedKey === (masked || "")) return undefined;
    if (trimmedKey === "") return "";
    if (!trimmedKey.includes("•")) return trimmedKey;
    return undefined;
  };

  const buildHeadersPayload = (): Record<string, string> | undefined => {
    if (pendingHeaders.length > 0) {
      return Object.fromEntries(pendingHeaders.map((h) => [h.key, h.value]));
    }
    if (clearSavedHeaders) {
      return {};
    }
    return undefined;
  };

  const handleSave = async () => {
    if (selectedProviderId === "custom" && !customName.trim()) {
      toast.add({
        title: "Name required",
        description: "Please enter a name for this custom provider.",
        variant: "destructive",
      });
      return;
    }

    const pendingModel = newModelInput.trim();
    const modelsToSave =
      pendingModel && !models.includes(pendingModel) ? [...models, pendingModel] : models;

    if (modelsToSave.length === 0 && embeddingModels.length === 0) {
      toast.add({
        title: "Model required",
        description: "Please add at least one model before saving.",
        variant: "destructive",
      });
      return;
    }

    const trimmedKey = apiKey.trim();
    if (selectedProviderId !== "custom" && !trimmedKey && !activeConfig?.has_api_key) {
      toast.add({
        title: "API key required",
        description: `Please enter an API key for ${selectedProviderId}.`,
        variant: "destructive",
      });
      return;
    }

    setIsSaving(true);
    try {
      const apiKeyToSend = buildPendingKey();
      const customHeadersToSend =
        selectedProviderId === "custom" ? buildHeadersPayload() : undefined;
      const isCustomEndpoint =
        selectedProviderId === "custom" || selectedProviderId === "openrouter";

      let updated: WorkspaceProviderConfigDto;
      if (selectedProviderId === "custom") {
        if (selectedCustomId === "new") {
          updated = await createCustomProviderConfig({
            custom_name: customName.trim(),
            models: modelsToSave,
            embedding_models: embeddingModels,
            base_url: baseUrl.trim() || null,
            api_key: apiKeyToSend,
            custom_headers: customHeadersToSend,
          });
        } else {
          updated = await updateProviderConfigById(selectedCustomId, {
            custom_name: customName.trim(),
            models: modelsToSave,
            embedding_models: embeddingModels,
            base_url: baseUrl.trim() || null,
            api_key: apiKeyToSend,
            custom_headers: customHeadersToSend,
          });
        }
      } else {
        updated = await upsertProviderConfig(selectedProviderId, {
          models: modelsToSave,
          embedding_models: EMBEDDING_PROVIDER_IDS.has(selectedProviderId) ? embeddingModels : undefined,
          base_url: isCustomEndpoint ? baseUrl.trim() || null : null,
          api_key: apiKeyToSend,
        });
      }

      const nextRows = allConfigs.some((c) => c.id === updated.id)
        ? allConfigs.map((c) => (c.id === updated.id ? updated : c))
        : [...allConfigs, updated];
      setAllConfigs(nextRows);
      // [Knowledge] Agents pick their embedding model from these lists
      void queryClient.invalidateQueries({ queryKey: queryKeys.knowledge(activeWorkspaceId) });
      syncSelection(selectedProviderId, nextRows, selectedProviderId === "custom" ? "new" : updated.id);
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("provider-configs-updated"));
      }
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

  const handleTestConnection = async () => {
    const modelToTest = activeModel || newModelInput.trim() || models[0];
    if (!modelToTest) {
      toast.add({
        title: "Model required",
        description: "Add or select a model to test connectivity.",
        variant: "destructive",
      });
      return;
    }

    setIsTesting(true);
    setTestResult(null);
    try {
      const isCustomEndpoint =
        selectedProviderId === "custom" || selectedProviderId === "openrouter";
      const res = await testProviderConnection({
        provider_id: selectedProviderId,
        config_id: activeConfig?.id || null,
        model_name: modelToTest,
        base_url: isCustomEndpoint ? baseUrl.trim() || null : null,
        api_key: buildPendingKey(),
        custom_headers: selectedProviderId === "custom" ? buildHeadersPayload() : undefined,
      });
      setTestResult({ ok: res.ok, message: res.message });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Connection test failed.";
      setTestResult({ ok: false, message: msg });
    } finally {
      setIsTesting(false);
    }
  };

  const confirm = useConfirmDialog();
  const requestDeleteActiveProvider = () =>
    confirm.ask({
      title: `Delete ${activeConfig?.custom_name || "this provider"}?`,
      description:
        "Its key and model list are removed. Agents using its models stop working until you pick another model. This cannot be undone.",
      onConfirm: handleDeleteActiveProvider,
    });

  const handleDeleteActiveProvider = async () => {
    if (!activeConfig) return;
    setIsSaving(true);
    try {
      await deleteProviderConfigById(activeConfig.id);
      const nextRows = allConfigs.filter((c) => c.id !== activeConfig.id);
      setAllConfigs(nextRows);
      syncSelection(selectedProviderId, nextRows, selectedProviderId === "custom" ? "new" : undefined);
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("provider-configs-updated"));
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to remove provider.";
      toast.add({ title: "Remove failed", description: msg, variant: "destructive" });
    } finally {
      setIsSaving(false);
    }
  };

  const currentProviderDef =
    SUPPORTED_PROVIDERS.find((p) => p.id === selectedProviderId) || SUPPORTED_PROVIDERS[0];

  const hasValidName = selectedProviderId !== "custom" || customName.trim().length > 0;
  const hasAtLeastOneModel =
    models.length > 0 || newModelInput.trim().length > 0 || embeddingModels.length > 0;
  const hasRequiredApiKey =
    selectedProviderId === "custom" ||
    apiKey.trim().length > 0 ||
    Boolean(activeConfig?.has_api_key);
  const canSaveProvider = hasValidName && hasAtLeastOneModel && hasRequiredApiKey;

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="pb-4 border-b border-zinc-200 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-zinc-900 tracking-tight">
              Models &amp; Providers
            </h1>
            <p className="text-xs text-zinc-500 mt-1">
              Configure LLM provider API keys (encrypted at rest) and available models for your organization.
            </p>
          </div>
          {onBackToAgentConfig && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={onBackToAgentConfig}
              className="h-8 text-xs gap-1 cursor-pointer"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              <span>Back to Agent Config</span>
            </Button>
          )}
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
                      onClick={requestDeleteActiveProvider}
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

            {selectedProviderId === "custom" && (
              <CustomHeadersEditor
                existingHeaderKeys={
                  clearSavedHeaders ? [] : activeConfig?.custom_header_keys || []
                }
                headers={pendingHeaders}
                onChange={setPendingHeaders}
                onClearExisting={() => {
                  setClearSavedHeaders(true);
                  setPendingHeaders([]);
                }}
              />
            )}

            <ModelListManager
              currentProviderDef={currentProviderDef}
              currentModelList={models}
              activeModel={activeModel}
              newModelInput={newModelInput}
              setNewModelInput={setNewModelInput}
              onSetActiveModel={setActiveModel}
              onAddModel={handleAddModel}
              onPickModel={addModel}
              onRemoveModel={handleRemoveModel}
              onResetProviderModels={() => {
                setModels([]);
                setActiveModel("");
              }}
            />

            <EmbeddingModelsManager
              providerId={selectedProviderId}
              providerName={currentProviderDef.name}
              names={embeddingModels}
              saved={activeConfig?.embedding_models ?? []}
              onChange={setEmbeddingModels}
            />

            {testResult && (
              <div
                className={`flex items-start gap-2 px-3 py-2.5 rounded-md border text-xs ${
                  testResult.ok
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                    : "border-rose-200 bg-rose-50 text-rose-800"
                }`}
              >
                {testResult.ok ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-600" />
                ) : (
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
                )}
                <span className="break-all">{testResult.message}</span>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 pb-10">
              <div>
                {selectedProviderId !== "custom" && activeConfig && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={isSaving}
                    onClick={handleDeleteActiveProvider}
                    className="text-xs text-rose-600 border-rose-200 hover:bg-rose-50 gap-1.5 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Remove Provider</span>
                  </Button>
                )}
              </div>

              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={isTesting || isSaving}
                  onClick={handleTestConnection}
                  className="text-xs gap-1.5 cursor-pointer"
                >
                  {isTesting ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Activity className="w-3.5 h-3.5" />
                  )}
                  <span>Test Connection</span>
                </Button>

                <Button
                  type="button"
                  size="sm"
                  disabled={isSaving || !canSaveProvider}
                  onClick={handleSave}
                  className="bg-zinc-900 hover:bg-zinc-800 text-white text-xs rounded-md font-medium px-4 py-1.5 gap-1.5 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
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
            </div>
          </>
        )}
      </div>
    </div>
  );
};
