"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { getSmtpSettings, getSsoSettings } from "@/lib/instanceApi";
import { queryKeys } from "@/lib/queryKeys";
import { InstanceStatusPanel } from "./InstanceStatusPanel";
import { InstanceUsersList } from "./InstanceUsersList";
import { SmtpSettingsForm } from "./SmtpSettingsForm";
import { SsoSettingsForm } from "./SsoSettingsForm";

/**
 * Instance administration: system status, sign-in, email server and accounts.
 *
 * Returns:
 *   React.ReactElement: The tab content.
 */
export const InstanceSettingsTab: React.FC = () => {
  // [Staleness] Forms seed from the cache once; never refetch behind unsaved edits
  const sso = useQuery({ queryKey: queryKeys.instanceSso(), queryFn: getSsoSettings, staleTime: Infinity });
  const smtp = useQuery({ queryKey: queryKeys.instanceSmtp(), queryFn: getSmtpSettings, staleTime: Infinity });
  const failure = (sso.error ?? smtp.error) as Error | null;

  return (
    <div className="space-y-5">
      <InstanceStatusPanel />
      {failure && <p className="text-xs text-red-700">{failure.message}</p>}
      {sso.data && <SsoSettingsForm initial={sso.data} />}
      {smtp.data && <SmtpSettingsForm initial={smtp.data} />}
      <InstanceUsersList />
    </div>
  );
};
