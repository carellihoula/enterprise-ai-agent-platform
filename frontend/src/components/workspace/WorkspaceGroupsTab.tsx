"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus, Trash2, Users } from "lucide-react";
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

  const handleToggleMember = async (group: WorkspaceGroupDto, userId: string) => {
    if (!canManageGroups) return;
    const exists = group.member_user_ids.includes(userId);
    const nextIds = exists
      ? group.member_user_ids.filter((id) => id !== userId)
      : [...group.member_user_ids, userId];

    try {
      const updated = await updateWorkspaceGroupMembers(workspaceId, group.id, nextIds);
      setGroups((prev) => prev.map((g) => (g.id === group.id ? updated : g)));
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to update group members.";
      toast.add({ title: "Update failed", description: msg, variant: "destructive" });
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
          <Button type="submit" size="sm" className="h-8 text-xs gap-1 bg-zinc-900 text-white cursor-pointer">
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
            <div
              key={group.id}
              className="p-4 rounded-lg border border-zinc-200 bg-white space-y-3"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Users className="w-4 h-4 text-zinc-600" />
                  <span className="text-xs font-semibold text-zinc-900">{group.name}</span>
                  <span className="text-[11px] text-zinc-400">
                    ({group.member_user_ids.length} members)
                  </span>
                </div>
                {canManageGroups && (
                  <button
                    type="button"
                    onClick={() => handleDelete(group.id)}
                    aria-label={`Delete group ${group.name}`}
                    className="p-1 text-zinc-400 hover:text-red-600 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>

              <div className="flex flex-wrap gap-2">
                {members.map((m) => {
                  const active = group.member_user_ids.includes(m.user_id);
                  return (
                    <button
                      key={m.user_id}
                      type="button"
                      disabled={!canManageGroups}
                      onClick={() => handleToggleMember(group, m.user_id)}
                      className={`px-2.5 py-1 rounded-full border text-[11px] transition-colors ${
                        active
                          ? "border-zinc-900 bg-zinc-900 text-white"
                          : "border-zinc-200 bg-zinc-50 text-zinc-600 hover:border-zinc-300"
                      } ${canManageGroups ? "cursor-pointer" : "cursor-default"}`}
                    >
                      {m.full_name || m.email}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
