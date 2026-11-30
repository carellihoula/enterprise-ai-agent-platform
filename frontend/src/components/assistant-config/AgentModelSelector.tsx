"use client";

import React, { useEffect, useState } from "react";
import { Cpu } from "lucide-react";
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
 * Allows selecting a pre-configured model (and specific custom provider instance when applicable)
 * from the Models menu.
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

  useEffect(() => {
    let active = true;
    listProviderConfigs()
      .then((rows) => {
        if (active) setAllConfigs(rows);
      })
      .catch(() => {
        // Ignore; empty catalog handled gracefully in UI
      })
      .finally(() => {
        if (active) setLoaded(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const customConfigs = allConfigs.filter((c) => c.provider_id === "custom");
  const providerCfg =
    selectedProviderId === "custom"
      ? customConfigs.find((c) => c.id === selectedProviderConfigId) || customConfigs[0]
      : allConfigs.find((c) => c.provider_id === selectedProviderId);

  // [Auto-Select Custom] When switching to custom and no config ID is bound yet, bind the first available one
  useEffect(() => {
    if (!loaded) return;
    if (selectedProviderId === "custom") {
      if (customConfigs.length > 0 && !customConfigs.some((c) => c.id === selectedProviderConfigId)) {
        onSelectProviderConfigId(customConfigs[0].id);
      }
    } else if (selectedProviderConfigId !== null) {
      onSelectProviderConfigId(null);
    }
  }, [loaded, selectedProviderId, selectedProviderConfigId, customConfigs, onSelectProviderConfigId]);

  const availableModels = providerCfg?.models || [];
  // [Compatibility] Preserve an agent's previously saved model even if not yet in the workspace catalog
  const selectableModels =
    activeModel && !availableModels.includes(activeModel)
      ? [activeModel, ...availableModels]
      : availableModels;

  useEffect(() => {
    if (loaded && !activeModel && availableModels.length > 0) {
      onSelectModel(availableModels[0]);
    }
  }, [loaded, activeModel, availableModels, onSelectModel]);

  return (
    <div className="space-y-3 pb-6 border-b border-zinc-200">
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

      {selectedProviderId === "custom" && customConfigs.length > 0 && (
        <div className="space-y-1.5">
          <Label className="text-[11px] font-medium text-zinc-600">Custom Provider Instance</Label>
          <Select
            value={providerCfg?.id || ""}
            onValueChange={(id) => {
              onSelectProviderConfigId(id);
              const nextCfg = customConfigs.find((c) => c.id === id);
              onSelectModel(nextCfg?.models?.[0] || "");
            }}
          >
            <SelectTrigger className="max-w-md h-9 bg-white">
              <SelectValue placeholder="Select a custom provider..." />
            </SelectTrigger>
            <SelectContent>
              {customConfigs.map((c) => (
                <SelectItem key={c.id} value={c.id}>
                  {c.custom_name || c.base_url || "Custom Provider"}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      )}

      {selectableModels.length === 0 ? (
        <div className="p-3 rounded-md border border-dashed border-zinc-300 bg-zinc-50/70 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-zinc-600">
            No models configured for{" "}
            <strong>
              {selectedProviderId === "custom" && providerCfg?.custom_name
                ? providerCfg.custom_name
                : selectedProviderId}
            </strong>{" "}
            yet.
          </span>
          {onOpenModelsConfig && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={onOpenModelsConfig}
              className="h-7 text-xs cursor-pointer"
            >
              Configure in Models
            </Button>
          )}
        </div>
      ) : (
        <Select value={activeModel} onValueChange={onSelectModel}>
          <SelectTrigger className="max-w-md h-9 bg-white">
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
      )}
    </div>
  );
};
