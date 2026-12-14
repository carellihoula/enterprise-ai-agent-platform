"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Users } from "lucide-react";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import { useAuth } from "@/contexts/AuthContext";
import {
  createResetLink,
  deactivateUser,
  listInstanceUsers,
  reactivateUser,
} from "@/lib/instanceApi";
import { queryKeys } from "@/lib/queryKeys";
import type { DeactivationResult, InstanceUser } from "@/types/instance";
import { InstanceUserRow } from "./InstanceUserRow";
import { SettingsSection } from "./SettingsSection";

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;

/**
 * Every account of the instance: hand over a password reset link, and deactivate the account
 * of someone who leaves (every session, API key and running agent stops at once).
 *
 * Returns:
 *   React.ReactElement: The accounts section.
 */
export const InstanceUsersList: React.FC = () => {
  const queryClient = useQueryClient();
  const { user: me } = useAuth();
  const confirm = useConfirmDialog();
  const { data: users = [], error } = useQuery({
    queryKey: queryKeys.instanceUsers(),
    queryFn: listInstanceUsers,
  });
  const [copiedFor, setCopiedFor] = useState<string | null>(null);
  const [lastDeactivation, setLastDeactivation] = useState<DeactivationResult | null>(null);

  const replaceUser = (updated: InstanceUser) =>
    queryClient.setQueryData<InstanceUser[]>(queryKeys.instanceUsers(), (prev) =>
      (prev ?? []).map((u) => (u.id === updated.id ? updated : u)),
    );

  const reset = useMutation({
    mutationFn: createResetLink,
    onSuccess: async (link, userId) => {
      await navigator.clipboard.writeText(link.url);
      setCopiedFor(userId);
      setTimeout(() => setCopiedFor(null), 2500);
    },
  });
  const deactivate = useMutation({
    mutationFn: deactivateUser,
    onSuccess: (result) => {
      replaceUser(result.user);
      setLastDeactivation(result);
    },
  });
  const reactivate = useMutation({
    mutationFn: reactivateUser,
    onSuccess: (user) => {
      replaceUser(user);
      setLastDeactivation(null);
    },
  });
  const failure = (reset.error ?? reactivate.error ?? error) as Error | null;
  const busy = reset.isPending || deactivate.isPending || reactivate.isPending;

  const askDeactivate = (user: InstanceUser) =>
    confirm.ask({
      title: `Deactivate ${user.full_name || user.email}?`,
      description:
        "They are signed out everywhere and can no longer sign in. Their work goes to their workspace owner.",
      confirmLabel: "Deactivate",
      onConfirm: () => deactivate.mutateAsync(user.id),
    });

  return (
    <SettingsSection
      icon={Users}
      title="Accounts"
      description="The people of your organization. A reset link is valid for 24 hours and can be used once."
    >
      {failure && <p className="text-xs text-red-700">{failure.message}</p>}
      {lastDeactivation && (
        <p className="text-xs text-zinc-600">
          {lastDeactivation.user.email} is deactivated: {plural(lastDeactivation.sessions_closed, "session")} ended,{" "}
          {plural(lastDeactivation.api_keys_revoked, "API key")} revoked, {plural(lastDeactivation.runs_stopped, "run")} stopped,{" "}
          {plural(lastDeactivation.items_transferred, "item")} handed over
          {lastDeactivation.items_kept > 0 && ` (${lastDeactivation.items_kept} kept: no other admin in their workspace)`}.
        </p>
      )}
      <div>
        {users.map((user) => (
          <InstanceUserRow
            key={user.id}
            user={user}
            isSelf={user.id === me?.id}
            linkCopied={copiedFor === user.id}
            busy={busy}
            onCopyResetLink={(u) => reset.mutate(u.id)}
            onDeactivate={askDeactivate}
            onReactivate={(u) => reactivate.mutate(u.id)}
          />
        ))}
      </div>
      {confirm.dialog}
    </SettingsSection>
  );
};
