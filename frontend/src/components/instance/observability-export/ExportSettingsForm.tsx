"use client";

import React, { useState } from "react";
import { Activity, Loader2, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { saveExportSettings, testExport } from "@/lib/instanceApi";
import { queryKeys } from "@/lib/queryKeys";
import type { ExportSettingsResponse, ExportTool } from "@/types/instance";
import { CheckResultNote } from "../CheckResultNote";
import { SettingsField } from "../SettingsField";
import { SettingsSection } from "../SettingsSection";
import { useSettingsSection } from "../useSettingsSection";
import { ExportCredentialFields } from "./ExportCredentialFields";
import { EXPORT_TOOLS, isSuggestedEndpoint } from "./exportTools";

interface ExportSettingsFormProps {
  initial: ExportSettingsResponse;
}

/**
 * Copy of the platform traces to the company's own observability tool (self-hosted only).
 *
 * Args:
 *   initial (ExportSettingsResponse): Saved settings, used to seed the form once.
 *
 * Returns:
 *   React.ReactElement: The form.
 */
export const ExportSettingsForm: React.FC<ExportSettingsFormProps> = ({ initial }) => {
  const [form, setForm] = useState(initial);
  const { submit, runTest, saving, testing, result } = useSettingsSection({
    queryKey: queryKeys.instanceExport(),
    save: saveExportSettings,
    test: testExport,
  });
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const preset = EXPORT_TOOLS[form.tool];

  const pickTool = (tool: ExportTool) =>
    // [Convenience] A suggested address follows the tool; a typed one is kept
    set({ tool, endpoint: isSuggestedEndpoint(form.endpoint) ? EXPORT_TOOLS[tool].defaultEndpoint : form.endpoint });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    submit({
      enabled: form.enabled,
      tool: form.tool,
      endpoint: form.endpoint,
      public_key: form.public_key,
      secret_key: form.secret_key,
      api_key: form.api_key,
      headers: form.headers,
      include_content: form.include_content,
    });
  };

  return (
    <SettingsSection
      icon={Activity}
      title="Observability export"
      description="Optional. Sends a copy of every trace to your own tool (Langfuse, Arize Phoenix, Datadog...). Logs & Traces and Usage keep working either way."
      source={initial.source}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <label className="flex items-center gap-2 text-xs text-zinc-700">
          <Switch checked={form.enabled} onCheckedChange={(enabled) => set({ enabled })} />
          Export traces
        </label>
        <SettingsField label="Tool">
          <Select value={form.tool} onValueChange={(v) => pickTool(v as ExportTool)}>
            <SelectTrigger className="w-full sm:w-72">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {(Object.keys(EXPORT_TOOLS) as ExportTool[]).map((tool) => (
                <SelectItem key={tool} value={tool}>
                  {EXPORT_TOOLS[tool].label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </SettingsField>
        <SettingsField label="Address" hint={preset.endpointHint}>
          <Input
            placeholder={preset.defaultEndpoint}
            value={form.endpoint}
            onChange={(e) => set({ endpoint: e.target.value })}
          />
        </SettingsField>
        <ExportCredentialFields form={form} onChange={set} />
        <div className="space-y-1">
          <label className="flex items-center gap-2 text-xs text-zinc-700">
            <Switch
              checked={form.include_content}
              onCheckedChange={(include_content) => set({ include_content })}
            />
            Include prompts and answers
          </label>
          <p className="flex gap-1.5 text-xs text-zinc-500">
            <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
            Your tool will hold conversation content, tool inputs and results. API keys, tokens
            and email addresses are masked first. Off: only names, durations, tokens and costs.
          </p>
        </div>
        <CheckResultNote result={result} />
        <div className="flex gap-2">
          <Button type="submit" size="sm" disabled={saving}>
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Save
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={runTest} disabled={testing}>
            {testing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Send test trace
          </Button>
        </div>
      </form>
    </SettingsSection>
  );
};
