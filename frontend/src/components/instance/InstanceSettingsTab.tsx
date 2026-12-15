"use client";

import React, { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { getExportSettings, getSmtpSettings, getSsoSettings } from "@/lib/instanceApi";
import { useAuth } from "@/contexts/AuthContext";
import { FEATURES } from "@/lib/features";
import { queryKeys } from "@/lib/queryKeys";
import { InstanceStatusPanel } from "./InstanceStatusPanel";
import { InstanceUsersList } from "./InstanceUsersList";
import { ExportSettingsForm } from "./observability-export";
import { ScimSettingsSection } from "./ScimSettingsSection";
import { SmtpSettingsForm } from "./SmtpSettingsForm";
import { SsoSettingsForm } from "./SsoSettingsForm";

/**
 * Instance administration: system status, sign-in, email server, observability export
 * (self-hosted only) and accounts. Directory
 * provisioning (self-hosted only) is on hold in this release.
 *
 * Returns:
 *   React.ReactElement: The tab content.
 */
export const InstanceSettingsTab: React.FC = () => {
  const { refreshProfile, deploymentMode } = useAuth();
  // [Fresh Rights] The profile loaded at sign-in may predate a removal of admin rights
  useEffect(() => {
    void refreshProfile().catch(() => undefined);
  }, [refreshProfile]);
  // [Staleness] Forms seed from the cache once; never refetch behind unsaved edits
  const sso = useQuery({ queryKey: queryKeys.instanceSso(), queryFn: getSsoSettings, staleTime: Infinity });
  const smtp = useQuery({ queryKey: queryKeys.instanceSmtp(), queryFn: getSmtpSettings, staleTime: Infinity });
  // [Self-Hosted Only] On the SaaS traces never leave the platform, and the route answers 404
  const exportSettings = useQuery({
    queryKey: queryKeys.instanceExport(),
    queryFn: getExportSettings,
    staleTime: Infinity,
    enabled: deploymentMode === "self_hosted",
  });
  const failure = (sso.error ?? smtp.error ?? exportSettings.error) as Error | null;

  return (
    <div className="space-y-5">
      <InstanceStatusPanel />
      {failure && <p className="text-xs text-red-700">{failure.message}</p>}
      {sso.data && <SsoSettingsForm initial={sso.data} />}
      {smtp.data && <SmtpSettingsForm initial={smtp.data} />}
      {exportSettings.data && <ExportSettingsForm initial={exportSettings.data} />}
      {/* [Self-Hosted Only] On the SaaS one directory would reach every team's accounts;
          [On Hold] hidden in this release, see lib/features.ts */}
      {FEATURES.scim && deploymentMode === "self_hosted" && <ScimSettingsSection />}
      <InstanceUsersList />
    </div>
  );
};
