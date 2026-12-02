"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { toast } from "@/components/ui/toast";
import {
  createWorkspaceGroup,
  deleteWorkspaceGroup,
  listWorkspaceGroups,
  listWorkspaceMembers,
  updateWorkspaceGroupMembers,
} from "@/lib/api";
import type { WorkspaceGroupDto, WorkspaceMemberDto } from "@/types/auth";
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
  const [groups, setGroups] = useState<WorkspaceGroupDto[]>([]);
  const [members, setMembers] = useState<WorkspaceMemberDto[]>([]);
  const [newName, setNewName] = useState("");
  const [loading, setLoading] = useState(true);
  const [updatingGroupId, setUpdatingGroupId] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [g, m] = await Promise.all([
        listWorkspaceGroups(workspaceId),
        listWorkspaceMembers(workspaceId),
      ]);
      setGroups(g);
      setMembers(m);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load groups.";
      toast.add({ title: "Error", description: msg, variant: "destructive" });
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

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
              onDelete={() => handleDelete(group.id)}
            />
          ))}
        </div>
      )}
    </div>
  );
};
