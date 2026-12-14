"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Info, KeyRound, RefreshCw, Trash2, UserCog } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import { createScimToken, getScimSettings, revokeScimToken } from "@/lib/instanceApi";
import { queryKeys } from "@/lib/queryKeys";
import type { ScimSettings } from "@/types/instance";
import { ScimCredential } from "./ScimCredential";
import { SettingsSection } from "./SettingsSection";

/**
 * Directory provisioning: the SCIM tenant URL and token to give Entra ID, Okta or another
 * directory, so accounts follow people joining and leaving the company.
 *
 * Returns:
 *   React.ReactElement: The section.
 */
export const ScimSettingsSection: React.FC = () => {
  const queryClient = useQueryClient();
  const confirm = useConfirmDialog();
  const { data, error } = useQuery({ queryKey: queryKeys.instanceScim(), queryFn: getScimSettings });
  // [Shown Once] The server never returns the token again, so it lives only in this view
  const [newToken, setNewToken] = useState<string | null>(null);

  const store = (settings: ScimSettings) => {
    queryClient.setQueryData(queryKeys.instanceScim(), { ...settings, token: null });
    setNewToken(settings.token);
  };
  const create = useMutation({ mutationFn: createScimToken, onSuccess: store });
  const revoke = useMutation({ mutationFn: revokeScimToken, onSuccess: store });
  const failure = (create.error ?? revoke.error ?? error) as Error | null;
  const busy = create.isPending || revoke.isPending;

  const askReplace = () =>
    confirm.ask({
      title: "Replace the provisioning token?",
      description:
        "The current token stops working at once.",
      confirmLabel: "Replace",
      onConfirm: () => create.mutateAsync(),
    });
  const askRevoke = () =>
    confirm.ask({
      title: "Turn off directory provisioning?",
      description:
        "Accounts are kept but no longer synced with your directory.",
      confirmLabel: "Turn off",
      onConfirm: () => revoke.mutateAsync(),
    });

  return (
    <SettingsSection
      icon={UserCog}
      title="Directory provisioning (SCIM)"
      description="Let Microsoft Entra ID, Okta or another directory create accounts for people who join and deactivate them when they leave."
    >
      {failure && <p className="text-xs text-red-700">{failure.message}</p>}
      {data && !data.available && !data.enabled && (
        <p className="flex items-start gap-1.5 text-xs text-zinc-600">
          <Info className="w-3.5 h-3.5 mt-0.5 shrink-0" />
          Needs the organization of a self-hosted installation, created by the first-run setup:
          people provisioned by the directory join it. This instance has none.
        </p>
      )}
      {data && (data.available || data.enabled) && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <Badge variant={data.enabled ? "default" : "outline"} className="text-[11px]">
              {data.enabled ? "On" : "Off"}
            </Badge>
            {data.enabled && data.created_at && (
              <span className="text-xs text-zinc-500">
                Token created {new Date(data.created_at).toLocaleDateString()}
              </span>
            )}
          </div>
          <ScimCredential label="Tenant URL" value={data.base_url} />
          {newToken && (
            <ScimCredential
              label="Secret token"
              value={newToken}
              hint="Copy it now: it is not shown again. Paste it in your directory's provisioning settings."
            />
          )}
          <div className="flex flex-wrap gap-2">
            {data.enabled ? (
              <>
                <Button type="button" size="sm" variant="outline" onClick={askReplace} disabled={busy}>
                  <RefreshCw className="w-3.5 h-3.5 mr-1.5" />
                  Replace token
                </Button>
                <Button type="button" size="sm" variant="outline" onClick={askRevoke} disabled={busy}>
                  <Trash2 className="w-3.5 h-3.5 mr-1.5 text-red-600" />
                  Turn off
                </Button>
              </>
            ) : (
              <Button type="button" size="sm" onClick={() => create.mutate()} disabled={busy}>
                <KeyRound className="w-3.5 h-3.5 mr-1.5" />
                Create token
              </Button>
            )}
          </div>
        </div>
      )}
      {confirm.dialog}
    </SettingsSection>
  );
};
