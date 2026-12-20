"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, CircleCheck, CircleAlert, Loader2 } from "lucide-react";
import { getInstanceStatus } from "@/lib/instanceApi";
import { queryKeys } from "@/lib/queryKeys";
import type { ComponentStatus } from "@/types/instance";
import { SettingsSection } from "./SettingsSection";

const COMPONENTS = [
  ["database", "Database"],
  ["cache", "Cache"],
  ["storage", "File storage"],
  ["email", "Email server"],
  ["sso", "Single sign-on"],
  ["disk", "Disk space"],
  ["backup", "Last backup"],
] as const;

/**
 * One component's state.
 */
const StatusRow: React.FC<{ label: string; status: ComponentStatus }> = ({ label, status }) => (
  <div className="flex items-start gap-2 py-2 border-b border-zinc-100 last:border-0">
    {status.ok ? (
      <CircleCheck className="w-4 h-4 text-emerald-600 mt-0.5 shrink-0" />
    ) : (
      <CircleAlert className="w-4 h-4 text-amber-600 mt-0.5 shrink-0" />
    )}
    <div className="min-w-0">
      <div className="text-xs font-medium text-zinc-800">{label}</div>
      <div className="text-xs text-zinc-500 break-all">{status.detail}</div>
    </div>
  </div>
);

/**
 * Health of the services the instance depends on, with its version.
 *
 * Returns:
 *   React.ReactElement: The status section.
 */
export const InstanceStatusPanel: React.FC = () => {
  const { data, error, isFetching } = useQuery({
    queryKey: queryKeys.instanceStatus(),
    queryFn: getInstanceStatus,
  });

  return (
    <SettingsSection
      icon={Activity}
      title="System status"
      description="Health of the services this instance depends on."
    >
      {error instanceof Error && <p className="text-xs text-red-700">{error.message}</p>}
      {!data && isFetching && <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />}
      {data && (
        <>
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-zinc-600">
            <span>
              Version <span className="font-medium text-zinc-900">{data.version}</span>
            </span>
            <span>
              Mode{" "}
              <span className="font-medium text-zinc-900">
                {data.deployment_mode === "self_hosted" ? "Self-hosted" : "SaaS"}
              </span>
            </span>
            <span>
              Accounts <span className="font-medium text-zinc-900">{data.users}</span>
            </span>
            <span className="break-all">
              Address <span className="font-medium text-zinc-900">{data.public_url}</span>
            </span>
          </div>
          <div>
            {COMPONENTS.map(([key, label]) => {
              const status = data[key];
              // [Optional Rows] Disk and backup only apply to some deployments
              return status ? <StatusRow key={key} label={label} status={status} /> : null;
            })}
          </div>
        </>
      )}
    </SettingsSection>
  );
};
