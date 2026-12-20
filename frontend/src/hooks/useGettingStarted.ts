/**
 * Progress of a new self-hosted instance through its first settings, for the getting-started
 * checklist on the administrator's home page.
 */

import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { useWorkspaceMembers } from "@/hooks/useWorkspaceDirectory";
import { listProviderConfigs } from "@/lib/api";
import { getSmtpSettings, getSsoSettings } from "@/lib/instanceApi";
import { queryKeys } from "@/lib/queryKeys";

export type GettingStartedStepId = "models" | "email" | "sso" | "team";

export interface GettingStartedStep {
  id: GettingStartedStepId;
  done: boolean;
  /** Optional steps do not keep the checklist open once the others are done. */
  optional: boolean;
}

/**
 * Reads what is already configured, from the same cached queries as the settings pages, so a
 * step is checked as soon as it is saved there.
 *
 * @param enabled - False to skip every request (not an instance administrator).
 * @returns The steps, and whether their state is still loading.
 */
export function useGettingStarted(enabled: boolean): {
  steps: GettingStartedStep[];
  isLoading: boolean;
} {
  const { activeWorkspaceId } = useAuth();
  const providers = useQuery({
    queryKey: queryKeys.providerConfigs(activeWorkspaceId),
    queryFn: listProviderConfigs,
    enabled: enabled && activeWorkspaceId !== null,
  });
  // [Cache] Same keys and staleness as Settings > Instance, which updates them on save
  const smtp = useQuery({
    queryKey: queryKeys.instanceSmtp(),
    queryFn: getSmtpSettings,
    staleTime: Infinity,
    enabled,
  });
  const sso = useQuery({
    queryKey: queryKeys.instanceSso(),
    queryFn: getSsoSettings,
    staleTime: Infinity,
    enabled,
  });
  const members = useWorkspaceMembers(enabled);

  const steps: GettingStartedStep[] = [
    { id: "models", done: (providers.data?.length ?? 0) > 0, optional: false },
    { id: "email", done: Boolean(smtp.data?.enabled && smtp.data.host), optional: false },
    { id: "sso", done: Boolean(sso.data?.enabled), optional: true },
    { id: "team", done: (members.data?.length ?? 0) > 1, optional: false },
  ];
  return {
    steps,
    isLoading: providers.isLoading || smtp.isLoading || sso.isLoading || members.isLoading,
  };
}
