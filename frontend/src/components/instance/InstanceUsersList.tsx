"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Users } from "lucide-react";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import { useAuth } from "@/contexts/AuthContext";
import {
  createResetLink,
  deactivateUser,
  deleteUser,
  listInstanceUsers,
  reactivateUser,
} from "@/lib/instanceApi";
import { queryKeys } from "@/lib/queryKeys";
import type { DeactivationResult, DeletionResult, InstanceUser } from "@/types/instance";
import { InstanceUserRow } from "./InstanceUserRow";
import { SettingsSection } from "./SettingsSection";

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;

const deactivationNotice = (r: DeactivationResult) =>
  `${r.user.email} is deactivated: ${plural(r.sessions_closed, "session")} ended, ` +
  `${plural(r.api_keys_revoked, "API key")} revoked, ${plural(r.runs_stopped, "run")} stopped, ` +
  `${plural(r.items_transferred, "item")} handed over` +
  (r.items_kept > 0 ? ` (${r.items_kept} kept: no other admin in their workspace).` : ".");

const deletionNotice = (r: DeletionResult) =>
  `${r.email} is deleted: ${plural(r.conversations_deleted, "conversation")} and ` +
  `${plural(r.workspaces_deleted, "personal workspace")} removed, ` +
  `${plural(r.items_transferred, "item")} and ${plural(r.workspaces_transferred, "workspace")} handed over.`;

/**
 * Every account of the instance: hand over a password reset link, and deactivate the account
 * of someone who leaves (every session, API key and running agent stops at once), then delete
 * it for good once the company no longer needs it.
 *
 * Returns:
 *   React.ReactElement: The accounts section.
 */
export const InstanceUsersList: React.FC = () => {
  const queryClient = useQueryClient();
  const { user: me, deploymentMode } = useAuth();
  const confirm = useConfirmDialog();
  const { data: users = [], error } = useQuery({
    queryKey: queryKeys.instanceUsers(),
    queryFn: listInstanceUsers,
  });
  const [copiedFor, setCopiedFor] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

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
      setNotice(deactivationNotice(result));
    },
  });
  const reactivate = useMutation({
    mutationFn: reactivateUser,
    onSuccess: (user) => {
      replaceUser(user);
      setNotice(null);
    },
  });
  const remove = useMutation({
    mutationFn: deleteUser,
    onSuccess: (result, userId) => {
      queryClient.setQueryData<InstanceUser[]>(queryKeys.instanceUsers(), (prev) =>
        (prev ?? []).filter((u) => u.id !== userId),
      );
      setNotice(deletionNotice(result));
    },
  });
  const failure = (reset.error ?? reactivate.error ?? error) as Error | null;
  const busy = reset.isPending || deactivate.isPending || reactivate.isPending || remove.isPending;

  const askDeactivate = (user: InstanceUser) =>
    confirm.ask({
      title: `Deactivate ${user.full_name || user.email}?`,
      description:
        "They are signed out everywhere and can no longer sign in. Their work goes to their workspace owner.",
      confirmLabel: "Deactivate",
      onConfirm: () => deactivate.mutateAsync(user.id),
    });

  const askDelete = (user: InstanceUser) =>
    confirm.ask({
      title: `Delete ${user.full_name || user.email}?`,
      description:
        "This cannot be undone. Their conversations, files, memories and personal workspace are deleted. Shared agents, skills, knowledge bases and workspaces go to an admin.",
      confirmLabel: "Delete account",
      onConfirm: () => remove.mutateAsync(user.id),
    });

  return (
    <SettingsSection
      icon={Users}
      title="Accounts"
      description={`${
        deploymentMode === "self_hosted" ? "The people of your organization." : "Every account on the platform."
      } A reset link is valid for 24 hours and can be used once.`}
    >
      {failure && <p className="text-xs text-red-700">{failure.message}</p>}
      {notice && <p className="text-xs text-zinc-600">{notice}</p>}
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
            onDelete={askDelete}
          />
        ))}
      </div>
      {confirm.dialog}
    </SettingsSection>
  );
};
