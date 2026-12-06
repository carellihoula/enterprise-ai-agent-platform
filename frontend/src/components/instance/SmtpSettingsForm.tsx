"use client";

import React, { useState } from "react";
import { Loader2, Mail } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { saveSmtpSettings, testSmtp } from "@/lib/instanceApi";
import { queryKeys } from "@/lib/queryKeys";
import type { SmtpSettingsResponse } from "@/types/instance";
import { CheckResultNote } from "./CheckResultNote";
import { SettingsField } from "./SettingsField";
import { SettingsSection } from "./SettingsSection";
import { useSettingsSection } from "./useSettingsSection";

interface SmtpSettingsFormProps {
  initial: SmtpSettingsResponse;
}

/**
 * Email server settings, optional: without them invitation and reset links are shared by hand.
 *
 * Args:
 *   initial (SmtpSettingsResponse): Saved settings, used to seed the form once.
 *
 * Returns:
 *   React.ReactElement: The form.
 */
export const SmtpSettingsForm: React.FC<SmtpSettingsFormProps> = ({ initial }) => {
  const [form, setForm] = useState(initial);
  const { submit, runTest, saving, testing, result } = useSettingsSection({
    queryKey: queryKeys.instanceSmtp(),
    save: saveSmtpSettings,
    test: testSmtp,
  });
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    submit({
      enabled: form.enabled,
      host: form.host,
      port: form.port,
      username: form.username,
      password: form.password,
      from_address: form.from_address,
      use_tls: form.use_tls,
    });
  };

  return (
    <SettingsSection
      icon={Mail}
      title="Email server"
      description="Optional. Used for invitations and password resets; without it, copy the links and send them yourself."
      source={initial.source}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <label className="flex items-center gap-2 text-xs text-zinc-700">
          <Switch checked={form.enabled} onCheckedChange={(enabled) => set({ enabled })} />
          Send emails
        </label>
        <div className="grid gap-4 sm:grid-cols-[1fr_120px]">
          <SettingsField label="SMTP host">
            <Input value={form.host} onChange={(e) => set({ host: e.target.value })} />
          </SettingsField>
          <SettingsField label="Port">
            <Input
              type="number"
              value={form.port}
              onChange={(e) => set({ port: Number(e.target.value) || 587 })}
            />
          </SettingsField>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <SettingsField label="Username">
            <Input
              autoComplete="off"
              value={form.username}
              onChange={(e) => set({ username: e.target.value })}
            />
          </SettingsField>
          <SettingsField label="Password">
            <Input
              type="password"
              autoComplete="new-password"
              value={form.password}
              onChange={(e) => set({ password: e.target.value })}
            />
          </SettingsField>
        </div>
        <SettingsField label="Sender address" hint="For example ai-platform@acme.com">
          <Input value={form.from_address} onChange={(e) => set({ from_address: e.target.value })} />
        </SettingsField>
        <label className="flex items-center gap-2 text-xs text-zinc-700">
          <Switch checked={form.use_tls} onCheckedChange={(use_tls) => set({ use_tls })} />
          Use STARTTLS
        </label>
        <CheckResultNote result={result} />
        <div className="flex gap-2">
          <Button type="submit" size="sm" disabled={saving}>
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Save
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={runTest} disabled={testing}>
            {testing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Send test email
          </Button>
        </div>
      </form>
    </SettingsSection>
  );
};
