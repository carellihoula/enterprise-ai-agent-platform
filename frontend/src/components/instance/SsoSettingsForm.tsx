"use client";

import React, { useState } from "react";
import { Copy, Check, KeyRound, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { saveSsoSettings, testSso } from "@/lib/instanceApi";
import { queryKeys } from "@/lib/queryKeys";
import type { SsoSettingsResponse } from "@/types/instance";
import { CheckResultNote } from "./CheckResultNote";
import { SettingsField } from "./SettingsField";
import { SettingsSection } from "./SettingsSection";
import { useSettingsSection } from "./useSettingsSection";

interface SsoSettingsFormProps {
  initial: SsoSettingsResponse;
}

/**
 * Enterprise sign-in (OpenID Connect) settings.
 *
 * Args:
 *   initial (SsoSettingsResponse): Saved settings, used to seed the form once.
 *
 * Returns:
 *   React.ReactElement: The form.
 */
export const SsoSettingsForm: React.FC<SsoSettingsFormProps> = ({ initial }) => {
  const [form, setForm] = useState({ ...initial, domains: initial.allowed_domains.join(", ") });
  const [copied, setCopied] = useState(false);
  const { submit, runTest, saving, testing, result } = useSettingsSection({
    queryKey: queryKeys.instanceSso(),
    save: saveSsoSettings,
    test: testSso,
  });
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    submit({
      enabled: form.enabled,
      issuer_url: form.issuer_url,
      client_id: form.client_id,
      client_secret: form.client_secret,
      button_label: form.button_label,
      allowed_domains: form.domains.split(/[\s,]+/).filter(Boolean),
    });
  };

  const copyRedirect = () => {
    navigator.clipboard.writeText(initial.redirect_uri);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <SettingsSection
      icon={KeyRound}
      title="Single sign-on"
      description="Let people sign in with your identity provider (Microsoft Entra ID, Google Workspace, Okta, Keycloak...)."
      source={initial.source}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <label className="flex items-center gap-2 text-xs text-zinc-700">
          <Switch checked={form.enabled} onCheckedChange={(enabled) => set({ enabled })} />
          Offer single sign-on on the sign-in page
        </label>
        <SettingsField
          label="Redirect URI"
          hint="Register this address in your identity provider's application."
        >
          <div className="flex gap-2">
            <Input value={initial.redirect_uri} readOnly className="text-xs font-mono" />
            <Button type="button" variant="outline" size="sm" onClick={copyRedirect}>
              {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
            </Button>
          </div>
        </SettingsField>
        <div className="grid gap-4 sm:grid-cols-2">
          <SettingsField label="Issuer URL" hint="For example https://login.microsoftonline.com/<tenant>/v2.0">
            <Input value={form.issuer_url} onChange={(e) => set({ issuer_url: e.target.value })} />
          </SettingsField>
          <SettingsField label="Button label">
            <Input value={form.button_label} onChange={(e) => set({ button_label: e.target.value })} />
          </SettingsField>
          <SettingsField label="Client ID">
            <Input value={form.client_id} onChange={(e) => set({ client_id: e.target.value })} />
          </SettingsField>
          <SettingsField label="Client secret">
            <Input
              type="password"
              autoComplete="off"
              value={form.client_secret}
              onChange={(e) => set({ client_secret: e.target.value })}
            />
          </SettingsField>
        </div>
        <SettingsField
          label="Allowed email domains"
          hint="Comma separated, for example acme.com. Leave empty to accept any account of the provider."
        >
          <Input value={form.domains} onChange={(e) => set({ domains: e.target.value })} />
        </SettingsField>
        <CheckResultNote result={result} />
        <div className="flex gap-2">
          <Button type="submit" size="sm" disabled={saving}>
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Save
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={runTest} disabled={testing}>
            {testing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Test provider
          </Button>
        </div>
      </form>
    </SettingsSection>
  );
};
