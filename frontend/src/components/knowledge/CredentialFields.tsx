import React from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import type { WorkspaceProviderConfigDto } from "@/types/agent";
import type { ModelCredentialsInput } from "@/types/knowledge";
import { configLabel, type ProviderChoice } from "./providerCatalog";

interface CredentialFieldsProps {
  provider: ProviderChoice;
  reusable: WorkspaceProviderConfigDto[];
  value: ModelCredentialsInput;
  onChange: (value: ModelCredentialsInput) => void;
  hasStoredKey?: boolean;
}

/**
 * Lets the user reuse a key already saved in Models for this provider, or enter another one.
 */
export const CredentialFields: React.FC<CredentialFieldsProps> = ({
  provider,
  reusable,
  value,
  onChange,
  hasStoredKey = false,
}) => {
  const canReuse = reusable.length > 0;
  const source = canReuse ? value.credential_source : "own";
  const showOwnFields = source === "own";
  const choice = (option: "models" | "own", label: string) => (
    <button
      type="button"
      onClick={() =>
        onChange({
          ...value,
          credential_source: option,
          provider_config_id: option === "models" ? reusable[0]?.id ?? null : null,
        })
      }
      className={cn(
        "rounded-md border px-3 py-1.5 text-[11px] font-medium transition-colors cursor-pointer",
        source === option
          ? "border-zinc-900 bg-zinc-900 text-white"
          : "border-zinc-200 text-zinc-700 hover:border-zinc-400",
      )}
    >
      {label}
    </button>
  );

  return (
    <div className="space-y-3">
      {canReuse && (
        <div className="space-y-1.5">
          <Label className="text-xs text-zinc-700">API key</Label>
          <div className="flex flex-wrap gap-1.5">
            {choice("models", "Use the key from Models")}
            {choice("own", "Use another key")}
          </div>
        </div>
      )}

      {source === "models" && reusable.length > 1 && (
        <Select
          value={value.provider_config_id ?? reusable[0].id}
          onValueChange={(id) => onChange({ ...value, provider_config_id: id })}
        >
          <SelectTrigger className="h-8 text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {reusable.map((config) => (
              <SelectItem key={config.id} value={config.id}>
                {configLabel(config)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
      {source === "models" && reusable.length === 1 && (
        <p className="text-[11px] text-zinc-500">
          Uses the key of <span className="font-medium text-zinc-700">{configLabel(reusable[0])}</span>{" "}
          configured in Models. Changing it there also applies here.
        </p>
      )}

      {showOwnFields && (provider.needsKey || provider.needsBaseUrl || provider.id === "ollama") && (
        <div className="grid gap-3 sm:grid-cols-2">
          {(provider.needsBaseUrl || provider.id === "ollama") && (
            <div className="space-y-1.5">
              <Label className="text-xs text-zinc-700">
                Base URL{provider.id === "ollama" && " (optional)"}
              </Label>
              <Input
                value={value.base_url ?? ""}
                onChange={(event) => onChange({ ...value, base_url: event.target.value })}
                placeholder={
                  provider.id === "ollama" ? "Default: this server's Ollama" : "https://gateway.example.com/v1"
                }
                className="h-8 font-mono text-xs"
              />
            </div>
          )}
          <div className="space-y-1.5">
            <Label className="text-xs text-zinc-700">
              API key{!provider.needsKey && " (optional)"}
            </Label>
            <Input
              type="password"
              autoComplete="off"
              value={value.api_key ?? ""}
              onChange={(event) => onChange({ ...value, api_key: event.target.value })}
              placeholder={hasStoredKey ? "Saved — leave empty to keep it" : "sk-..."}
              className="h-8 font-mono text-xs"
            />
          </div>
        </div>
      )}
    </div>
  );
};
