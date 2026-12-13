"use client";

import React, { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { toast } from "@/components/ui/toast";
import { useWorkspaceGroups, useWorkspaceMembers } from "@/hooks/useWorkspaceDirectory";
import {
  createWorkspaceGroup,
  deleteWorkspaceGroup,
  updateWorkspaceGroupMembers,
} from "@/lib/api";
import { queryKeys } from "@/lib/queryKeys";
import type { WorkspaceGroupDto } from "@/types/auth";
import { WorkspaceGroupCard } from "./WorkspaceGroupCard";

interface WorkspaceGroupsTabProps {
  workspaceId: string;
  canManageGroups: boolean;
}

/**
 * Manages user groups inside the active workspace for fine-grained agent sharing.
 */
export const WorkspaceGroupsTab: React.FC<WorkspaceGroupsTabProps> = ({
  workspaceId,
  canManageGroups,
}) => {
  const queryClient = useQueryClient();
  const groupsQuery = useWorkspaceGroups();
  const membersQuery = useWorkspaceMembers();
  const groups = groupsQuery.data ?? [];
  const members = membersQuery.data ?? [];
  const loading = groupsQuery.isLoading || membersQuery.isLoading;
  const loadError = groupsQuery.error ?? membersQuery.error;
  const [newName, setNewName] = useState("");
  const [updatingGroupId, setUpdatingGroupId] = useState<string | null>(null);

  // [Cache] Mutations write the server's answer straight into the shared groups cache
  const setGroups = (update: (prev: WorkspaceGroupDto[]) => WorkspaceGroupDto[]) => {
    queryClient.setQueryData<WorkspaceGroupDto[]>(queryKeys.groups(workspaceId), (prev) =>
      update(prev ?? []),
    );
    // [Consistency] Group usage figures are computed from current members
    void queryClient.invalidateQueries({ queryKey: queryKeys.observability(workspaceId) });
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    try {
      const created = await createWorkspaceGroup(workspaceId, newName.trim());
      setGroups((prev) => [...prev, created]);
      setNewName("");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to create group.";
      toast.add({ title: "Group creation failed", description: msg, variant: "destructive" });
    }
  };

  const handleSetMembers = async (group: WorkspaceGroupDto, nextIds: string[]) => {
    if (!canManageGroups) return;
    // [Concurrency] One update at a time per group: the API replaces the whole member list
    setUpdatingGroupId(group.id);
    try {
      const updated = await updateWorkspaceGroupMembers(workspaceId, group.id, nextIds);
      setGroups((prev) => prev.map((g) => (g.id === group.id ? updated : g)));
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to update group members.";
      toast.add({ title: "Update failed", description: msg, variant: "destructive" });
    } finally {
      setUpdatingGroupId(null);
    }
  };

  const confirm = useConfirmDialog();
  const handleDelete = async (groupId: string) => {
    try {
      await deleteWorkspaceGroup(workspaceId, groupId);
      setGroups((prev) => prev.filter((g) => g.id !== groupId));
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to delete group.";
      toast.add({ title: "Delete failed", description: msg, variant: "destructive" });
    }
  };

  if (loading) {
    return <p className="text-xs text-zinc-500">Loading groups…</p>;
  }

  if (loadError) {
    return (
      <p className="text-xs text-red-600">
        {loadError instanceof Error ? loadError.message : "Failed to load groups."}
      </p>
    );
  }

  return (
    <div className="space-y-4">
      {canManageGroups && (
        <form onSubmit={handleCreate} className="flex gap-2">
          <Input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="New group name (e.g., Support, Engineering)"
            className="h-8 text-xs max-w-xs"
          />
          <Button
            type="submit"
            size="sm"
            className="h-8 text-xs gap-1 bg-zinc-900 text-white cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Create Group</span>
          </Button>
        </form>
      )}

      {groups.length === 0 ? (
        <div className="p-4 rounded-lg border border-zinc-200 bg-white text-xs text-zinc-500">
          No groups yet. Create groups to share specific agents with teams.
        </div>
      ) : (
        <div className="space-y-3">
          {groups.map((group) => (
            <WorkspaceGroupCard
              key={group.id}
              group={group}
              members={members}
              canManage={canManageGroups}
              isUpdating={updatingGroupId === group.id}
              onAddMember={(userId) => handleSetMembers(group, [...group.member_user_ids, userId])}
              onRemoveMember={(userId) =>
                handleSetMembers(
                  group,
                  group.member_user_ids.filter((id) => id !== userId),
                )
              }
              onDelete={() =>
                confirm.ask({
                  title: `Delete the group ${group.name}?`,
                  description: "Agents shared with this group are no longer shared with its members. This cannot be undone.",
                  onConfirm: () => handleDelete(group.id),
                })
              }
            />
          ))}
        </div>
      )}
      {confirm.dialog}
    </div>
  );
};
