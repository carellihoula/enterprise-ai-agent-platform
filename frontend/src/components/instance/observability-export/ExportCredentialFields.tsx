"use client";

import React from "react";
import { Input } from "@/components/ui/input";
import type { ExportSettings } from "@/types/instance";
import { SettingsField } from "../SettingsField";

interface ExportCredentialFieldsProps {
  form: ExportSettings;
  onChange: (patch: Partial<ExportSettings>) => void;
}

/**
 * Credentials of the selected observability tool: a key pair, an API key, or raw headers.
 *
 * Args:
 *   form (ExportSettings): Current form values.
 *   onChange ((patch: Partial<ExportSettings>) => void): Updates some values.
 *
 * Returns:
 *   React.ReactElement: The credential fields of the tool.
 */
export const ExportCredentialFields: React.FC<ExportCredentialFieldsProps> = ({ form, onChange }) => {
  if (form.tool === "langfuse") {
    return (
      <div className="grid gap-4 sm:grid-cols-2">
        <SettingsField label="Public key" hint="Langfuse > Project settings > API keys">
          <Input
            autoComplete="off"
            placeholder="pk-lf-..."
            value={form.public_key}
            onChange={(e) => onChange({ public_key: e.target.value })}
          />
        </SettingsField>
        <SettingsField label="Secret key">
          <Input
            type="password"
            autoComplete="new-password"
            placeholder="sk-lf-..."
            value={form.secret_key}
            onChange={(e) => onChange({ secret_key: e.target.value })}
          />
        </SettingsField>
      </div>
    );
  }
  if (form.tool === "phoenix") {
    return (
      <SettingsField label="API key" hint="Only when authentication is on in your Phoenix.">
        <Input
          type="password"
          autoComplete="new-password"
          value={form.api_key}
          onChange={(e) => onChange({ api_key: e.target.value })}
        />
      </SettingsField>
    );
  }
  return (
    <SettingsField
      label="Headers"
      hint="Authentication your tool asks for, as key=value pairs separated by commas. Example: Authorization=Bearer abc123"
    >
      <Input
        type="password"
        autoComplete="new-password"
        value={form.headers}
        onChange={(e) => onChange({ headers: e.target.value })}
      />
    </SettingsField>
  );
};
