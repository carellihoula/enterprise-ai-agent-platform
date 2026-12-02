"use client";

import React, { useMemo } from "react";
import { Trash2, UserMinus, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Combobox } from "@/components/ui/combobox";
import type { WorkspaceGroupDto, WorkspaceMemberDto } from "@/types/auth";

interface WorkspaceGroupCardProps {
  group: WorkspaceGroupDto;
  /** All members of the workspace; candidates are those not yet in the group. */
  members: WorkspaceMemberDto[];
  canManage: boolean;
  isUpdating: boolean;
  onAddMember: (userId: string) => void;
  onRemoveMember: (userId: string) => void;
  onDelete: () => void;
}

function memberLabel(member: WorkspaceMemberDto): string {
  return member.full_name?.trim() || member.email;
}

/**
 * One workspace group: its member list with removal, and a searchable picker to add members.
 */
export const WorkspaceGroupCard: React.FC<WorkspaceGroupCardProps> = ({
  group,
  members,
  canManage,
  isUpdating,
  onAddMember,
  onRemoveMember,
  onDelete,
}) => {
  const groupMembers = useMemo(
    () =>
      members
        .filter((m) => group.member_user_ids.includes(m.user_id))
        .sort((a, b) => memberLabel(a).localeCompare(memberLabel(b))),
    [members, group.member_user_ids],
  );
  const candidates = useMemo(
    () =>
      members
        .filter((m) => !group.member_user_ids.includes(m.user_id))
        .map((m) => ({
          id: m.user_id,
          label: memberLabel(m),
          keywords: [m.full_name?.trim() ?? "", m.email].filter(Boolean),
        }))
        .sort((a, b) => a.label.localeCompare(b.label)),
    [members, group.member_user_ids],
  );

  return (
    <div className="p-4 rounded-lg border border-zinc-200 bg-white space-y-3">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <Users className="w-4 h-4 shrink-0 text-zinc-600" />
          <span className="text-xs font-semibold text-zinc-900 truncate">{group.name}</span>
          <span className="text-[11px] text-zinc-400 shrink-0">
            {groupMembers.length} {groupMembers.length === 1 ? "member" : "members"}
          </span>
        </div>
        {canManage && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onDelete}
            aria-label={`Delete group ${group.name}`}
            className="text-zinc-400 hover:text-red-600"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </Button>
        )}
      </div>

      {canManage && (
        <Combobox
          // [Action Picker] No value is kept: picking a member adds them right away
          value={null}
          options={candidates}
          onChange={onAddMember}
          placeholder={candidates.length ? "Add a member" : "Everyone is already in this group"}
          searchPlaceholder="Search by name or email..."
          emptyText="No member found."
          disabled={isUpdating || candidates.length === 0}
        />
      )}

      {groupMembers.length === 0 ? (
        <p className="text-[11px] text-zinc-400">No members yet.</p>
      ) : (
        <ul className="divide-y divide-zinc-100 rounded-md border border-zinc-100">
          {groupMembers.map((member) => (
            <li
              key={member.user_id}
              className="flex items-center justify-between gap-3 px-3 py-1.5 text-xs"
            >
              <span className="truncate text-zinc-800">{memberLabel(member)}</span>
              {canManage && (
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={isUpdating}
                  onClick={() => onRemoveMember(member.user_id)}
                  aria-label={`Remove ${memberLabel(member)} from ${group.name}`}
                  className="h-7 text-zinc-400 hover:text-red-600"
                >
                  <UserMinus className="w-3.5 h-3.5" />
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};
