"use client";

import React, { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { UserPlus, Trash2, Copy, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useWorkspaceMembers } from "@/hooks/useWorkspaceDirectory";
import {
  createWorkspaceInvitation,
  removeWorkspaceMember,
  updateWorkspaceMemberRole,
} from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";

interface WorkspaceMembersTabProps {
  workspaceId: string;
  currentUserId: string;
  canManageMembers: boolean;
  /** False for personal workspaces, which cannot invite collaborators. */
  allowInvitations: boolean;
}

const ROLES = ["owner", "admin", "builder", "member", "viewer"] as const;

export const WorkspaceMembersTab: React.FC<WorkspaceMembersTabProps> = ({
  workspaceId,
  currentUserId,
  canManageMembers,
  allowInvitations,
}) => {
  const queryClient = useQueryClient();
  const membersQuery = useWorkspaceMembers();
  const members = membersQuery.data ?? [];
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("member");
  const [sentInvite, setSentInvite] = useState<{
    email: string;
    link: string;
    emailSent: boolean;
  } | null>(null);
  const [copied, setCopied] = useState(false);
  const [actionError, setError] = useState<string | null>(null);
  const loadError =
    membersQuery.error instanceof Error ? membersQuery.error.message : null;
  const error = actionError ?? loadError;

  // [Cache] Membership changes also affect group member lists shown elsewhere
  const loadMembers = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.members(workspaceId) }),
      queryClient.invalidateQueries({ queryKey: queryKeys.groups(workspaceId) }),
    ]);
  };

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSentInvite(null);
    try {
      const targetEmail = inviteEmail.trim();
      const inv = await createWorkspaceInvitation(workspaceId, targetEmail, inviteRole);
      const origin = typeof window !== "undefined" ? window.location.origin : "";
      setSentInvite({
        email: targetEmail,
        link: `${origin}/?invite_token=${encodeURIComponent(inv.invite_token)}`,
        emailSent: inv.email_sent !== false,
      });
      setInviteEmail("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invitation failed");
    }
  };

  const handleRoleChange = async (userId: string, role: string) => {
    setError(null);
    try {
      await updateWorkspaceMemberRole(workspaceId, userId, role);
      await loadMembers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Role update failed");
    }
  };

  const confirm = useConfirmDialog();
  const handleRemove = async (userId: string) => {
    setError(null);
    try {
      await removeWorkspaceMember(workspaceId, userId);
      await loadMembers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove member");
    }
  };

  const copyInviteLink = () => {
    if (!sentInvite) return;
    navigator.clipboard.writeText(sentInvite.link);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="space-y-5">
      {error && (
        <div className="p-2.5 rounded-md bg-red-50 border border-red-200 text-xs text-red-700">
          {error}
        </div>
      )}

      {!allowInvitations && (
        <div className="p-3 rounded-lg border border-zinc-200 bg-zinc-50/70 text-xs text-zinc-600">
          This is a personal workspace, so it has a single member. Create a team workspace to
          invite collaborators.
        </div>
      )}

      {canManageMembers && allowInvitations && (
        <form
          onSubmit={handleInvite}
          className="p-4 rounded-lg border border-zinc-200 bg-zinc-50/70 space-y-3"
        >
          <div className="text-xs font-medium text-zinc-700 flex items-center gap-1.5">
            <UserPlus className="w-3.5 h-3.5" />
            <span>Invite Team Member</span>
          </div>
          <div className="flex flex-wrap gap-2">
            <Input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="colleague@company.com"
              className="flex-1 min-w-[200px] h-8 text-xs bg-white"
            />
            <Select value={inviteRole} onValueChange={setInviteRole}>
              <SelectTrigger className="w-[120px] h-8 bg-white">
                <SelectValue placeholder="Role" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="admin">Admin</SelectItem>
                <SelectItem value="builder">Builder</SelectItem>
                <SelectItem value="member">Member</SelectItem>
                <SelectItem value="viewer">Viewer</SelectItem>
              </SelectContent>
            </Select>
            <Button type="submit" size="sm" className="h-8 text-xs bg-zinc-900 text-white cursor-pointer">
              Send Invite
            </Button>
          </div>
          {sentInvite && (
            <div
              className={
                sentInvite.emailSent
                  ? "flex flex-wrap items-center justify-between gap-2 p-2.5 rounded bg-emerald-50 border border-emerald-200 text-xs text-emerald-800"
                  : "flex flex-wrap items-center justify-between gap-2 p-2.5 rounded bg-amber-50 border border-amber-200 text-xs text-amber-900"
              }
            >
              {sentInvite.emailSent ? (
                <span>
                  Invitation sent to <strong>{sentInvite.email}</strong>.
                </span>
              ) : (
                <span>
                  No email server is configured: send this invitation link to{" "}
                  <strong>{sentInvite.email}</strong> yourself.
                </span>
              )}
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={copyInviteLink}
                className="h-7 px-2.5 text-xs gap-1.5 bg-white text-zinc-800 cursor-pointer"
              >
                {copied ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="w-3.5 h-3.5" />
                    <span>Copy invite link</span>
                  </>
                )}
              </Button>
            </div>
          )}
        </form>
      )}

      <div className="border border-zinc-200 rounded-lg divide-y divide-zinc-200 bg-white">
        {members.map((m) => (
          <div key={m.user_id} className="p-3 flex items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="text-sm font-medium text-zinc-900 truncate">
                {m.full_name || m.email}
                {m.user_id === currentUserId && (
                  <span className="ml-2 text-[12px] text-zinc-400">(you)</span>
                )}
              </div>
              <div className="text-xs text-zinc-500 truncate">{m.email}</div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {canManageMembers && m.user_id !== currentUserId ? (
                <Select value={m.role} onValueChange={(val) => handleRoleChange(m.user_id, val)}>
                  <SelectTrigger className="w-[110px] h-8 bg-white capitalize">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {ROLES.map((r) => (
                      <SelectItem key={r} value={r} className="capitalize">
                        {r}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : (
                <Badge variant="secondary" className="text-xs capitalize">
                  {m.role}
                </Badge>
              )}
              {canManageMembers && m.user_id !== currentUserId && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    confirm.ask({
                      title: `Remove ${m.full_name || m.email}?`,
                      description: "They lose access to this workspace at once. Their agents go to the workspace owner.",
                      confirmLabel: "Remove",
                      onConfirm: () => handleRemove(m.user_id),
                    })
                  }
                  aria-label={`Remove ${m.full_name || m.email}`}
                  className="h-8 w-8 p-0 text-zinc-400 hover:text-red-600 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </Button>
              )}
            </div>
          </div>
        ))}
      </div>
      {confirm.dialog}
    </div>
  );
};
