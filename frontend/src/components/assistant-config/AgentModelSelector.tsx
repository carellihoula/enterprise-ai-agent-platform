"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Cpu, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { listProviderConfigs } from "@/lib/api";
import type { WorkspaceProviderConfigDto } from "@/types/agent";

interface AgentModelSelectorProps {
  selectedProviderId: string;
  selectedProviderConfigId: string | null;
  onSelectProviderConfigId: (configId: string | null) => void;
  activeModel: string;
  onSelectModel: (modelName: string) => void;
  onOpenModelsConfig?: () => void;
}

/**
 * Allows selecting a pre-configured model (or custom provider instance) from the Models menu.
 */
export const AgentModelSelector: React.FC<AgentModelSelectorProps> = ({
  selectedProviderId,
  selectedProviderConfigId,
  onSelectProviderConfigId,
  activeModel,
  onSelectModel,
  onOpenModelsConfig,
}) => {
  const [allConfigs, setAllConfigs] = useState<WorkspaceProviderConfigDto[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);

  const loadConfigs = useCallback(async () => {
    setIsRefreshing(true);
    try {
      const rows = await listProviderConfigs();
      setAllConfigs(rows);
    } catch {
      // Ignore; empty catalog handled gracefully in UI
    } finally {
      setLoaded(true);
      setIsRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadConfigs();
    const onUpdated = () => {
      void loadConfigs();
    };
    window.addEventListener("provider-configs-updated", onUpdated);
    return () => {
      window.removeEventListener("provider-configs-updated", onUpdated);
    };
  }, [loadConfigs]);

  const isCustom = selectedProviderId === "custom";
  const customConfigs = allConfigs.filter((c) => c.provider_id === "custom");
  const selectedCustomCfg = isCustom
    ? customConfigs.find((c) => c.id === selectedProviderConfigId) || customConfigs[0]
    : undefined;

  const standardCfg = !isCustom
    ? allConfigs.find((c) => c.provider_id === selectedProviderId)
    : undefined;
  const availableModels = isCustom
    ? selectedCustomCfg?.models || []
    : standardCfg?.models || [];

  // [Compatibility] Preserve an agent's previously saved model even if not yet in the workspace catalog
  const selectableModels =
    !isCustom && activeModel && !availableModels.includes(activeModel)
      ? [activeModel, ...availableModels]
      : availableModels;

  useEffect(() => {
    if (!loaded) return;
    if (isCustom) {
      if (selectedCustomCfg) {
        if (selectedProviderConfigId !== selectedCustomCfg.id) {
          onSelectProviderConfigId(selectedCustomCfg.id);
        }
        if (!activeModel && selectedCustomCfg.models.length > 0) {
          onSelectModel(selectedCustomCfg.models[0]);
        }
      }
    } else {
      if (selectedProviderConfigId !== null) {
        onSelectProviderConfigId(null);
      }
      if (!activeModel && availableModels.length > 0) {
        onSelectModel(availableModels[0]);
      }
    }
  }, [
    loaded,
    isCustom,
    selectedCustomCfg,
    selectedProviderConfigId,
    activeModel,
    availableModels,
    onSelectProviderConfigId,
    onSelectModel,
  ]);

  const hasNoConfig = isCustom ? customConfigs.length === 0 : selectableModels.length === 0;

  return (
    <div className="space-y-2.5 pb-6 border-b border-zinc-200">
      <div className="flex items-center justify-between gap-2">
        <Label className="text-xs font-semibold text-zinc-900 flex items-center gap-1.5">
          <Cpu className="w-3.5 h-3.5 text-zinc-500" />
          <span>2. Model</span>
        </Label>
        {onOpenModelsConfig && (
          <button
            type="button"
            onClick={onOpenModelsConfig}
            className="text-xs font-medium text-zinc-600 hover:text-zinc-900 underline cursor-pointer"
          >
            Manage in Models
          </button>
        )}
      </div>

      {hasNoConfig ? (
        <div className="p-3 rounded-md border border-dashed border-zinc-300 bg-zinc-50/70 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-zinc-600">
            No models configured for <strong>{selectedProviderId}</strong> yet.
          </span>
          {onOpenModelsConfig && (
            <div className="flex items-center gap-1.5">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={isRefreshing}
                onClick={() => void loadConfigs()}
                title="Refresh models list"
                aria-label="Refresh models list"
                className="h-7 w-7 p-0 cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={onOpenModelsConfig}
                className="h-7 text-xs cursor-pointer"
              >
                Configure in Models
              </Button>
            </div>
          )}
        </div>
      ) : isCustom ? (
        <div className="space-y-2.5">
          <div className="flex items-center gap-2 max-w-md">
            <Select
              value={selectedCustomCfg?.id || ""}
              onValueChange={(id) => {
                onSelectProviderConfigId(id);
                const nextCfg = customConfigs.find((c) => c.id === id);
                onSelectModel(nextCfg?.models?.[0] || "");
              }}
            >
              <SelectTrigger className="flex-1 h-9 bg-white">
                <SelectValue placeholder="Select a custom provider..." />
              </SelectTrigger>
              <SelectContent>
                {customConfigs.map((cfg) => (
                  <SelectItem key={cfg.id} value={cfg.id}>
                    {cfg.custom_name || cfg.base_url || "Custom"}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isRefreshing}
              onClick={() => void loadConfigs()}
              title="Refresh models list"
              aria-label="Refresh models list"
              className="h-9 w-9 p-0 shrink-0 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
            </Button>
          </div>

          {availableModels.length > 1 && (
            <Select value={activeModel} onValueChange={onSelectModel}>
              <SelectTrigger className="max-w-md h-9 bg-white">
                <SelectValue placeholder="Select a model..." />
              </SelectTrigger>
              <SelectContent>
                {availableModels.map((model) => (
                  <SelectItem key={model} value={model} className="font-mono">
                    {model}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        </div>
      ) : (
        <div className="flex items-center gap-2 max-w-md">
          <Select value={activeModel} onValueChange={onSelectModel}>
            <SelectTrigger className="flex-1 h-9 bg-white">
              <SelectValue placeholder="Select a model..." />
            </SelectTrigger>
            <SelectContent>
              {selectableModels.map((model) => (
                <SelectItem key={model} value={model} className="font-mono">
                  {model}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isRefreshing}
            onClick={() => void loadConfigs()}
            title="Refresh models list"
            aria-label="Refresh models list"
            className="h-9 w-9 p-0 shrink-0 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
          </Button>
        </div>
      )}
    </div>
  );
};
