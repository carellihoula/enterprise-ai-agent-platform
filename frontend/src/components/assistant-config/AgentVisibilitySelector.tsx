"use client";

import React, { useEffect, useState } from "react";
import { Globe, Lock, Users } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { listWorkspaceGroups, listWorkspaceMembers } from "@/lib/api";
import type { AgentVisibility } from "@/types/agent";
import type { WorkspaceGroupDto, WorkspaceMemberDto } from "@/types/auth";

interface AgentVisibilitySelectorProps {
  visibility: AgentVisibility;
  setVisibility: (val: AgentVisibility) => void;
  sharedGroupIds: string[];
  setSharedGroupIds: (ids: string[]) => void;
  sharedUserIds: string[];
  setSharedUserIds: (ids: string[]) => void;
}

const VISIBILITY_OPTIONS: Array<{
  value: AgentVisibility;
  label: string;
  description: string;
  Icon: React.ComponentType<{ className?: string }>;
}> = [
  {
    value: "private",
    label: "Private",
    description: "Only you and organization admins",
    Icon: Lock,
  },
  {
    value: "shared",
    label: "Shared",
    description: "Selected users and/or groups",
    Icon: Users,
  },
  {
    value: "workspace_public",
    label: "Everyone in organization",
    description: "All members of this organization",
    Icon: Globe,
  },
];

/**
 * Allows an agent author or admin to configure agent sharing within the active organization.
 */
export const AgentVisibilitySelector: React.FC<AgentVisibilitySelectorProps> = ({
  visibility,
  setVisibility,
  sharedGroupIds,
  setSharedGroupIds,
  sharedUserIds,
  setSharedUserIds,
}) => {
  const { activeWorkspaceId } = useAuth();
  const [groups, setGroups] = useState<WorkspaceGroupDto[]>([]);
  const [members, setMembers] = useState<WorkspaceMemberDto[]>([]);
  const [userSearch, setUserSearch] = useState("");

  useEffect(() => {
    if (!activeWorkspaceId) return;
    Promise.all([
      listWorkspaceGroups(activeWorkspaceId).catch(() => []),
      listWorkspaceMembers(activeWorkspaceId).catch(() => []),
    ]).then(([g, m]) => {
      setGroups(g);
      setMembers(m);
    });
  }, [activeWorkspaceId]);

  const isShared = visibility === "shared" || visibility === "groups";

  const toggleGroup = (groupId: string) => {
    setSharedGroupIds(
      sharedGroupIds.includes(groupId)
        ? sharedGroupIds.filter((id) => id !== groupId)
        : [...sharedGroupIds, groupId],
    );
  };

  const toggleUser = (userId: string) => {
    setSharedUserIds(
      sharedUserIds.includes(userId)
        ? sharedUserIds.filter((id) => id !== userId)
        : [...sharedUserIds, userId],
    );
  };

  const filteredMembers = members.filter((m) => {
    const q = userSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      m.email.toLowerCase().includes(q) || (m.full_name || "").toLowerCase().includes(q)
    );
  });

  return (
    <div className="p-4 rounded-lg border border-zinc-200 bg-white space-y-3">
      <div>
        <h3 className="text-xs font-semibold text-zinc-900">Access &amp; Sharing</h3>
        <p className="text-[11px] text-zinc-500 mt-0.5">
          Control who inside your organization can view and use this agent.
        </p>
      </div>

      <div className="grid sm:grid-cols-3 gap-2">
        {VISIBILITY_OPTIONS.map(({ value, label, description, Icon }) => {
          const active = value === "shared" ? isShared : visibility === value;
          return (
            <button
              key={value}
              type="button"
              onClick={() => setVisibility(value)}
              className={`flex flex-col items-start gap-1 p-3 rounded-md border text-left transition-colors cursor-pointer ${
                active
                  ? "border-zinc-900 bg-zinc-50 ring-1 ring-zinc-900"
                  : "border-zinc-200 bg-white hover:border-zinc-300"
              }`}
            >
              <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-900">
                <Icon className="w-3.5 h-3.5" />
                <span>{label}</span>
              </div>
              <span className="text-[11px] text-zinc-500">{description}</span>
            </button>
          );
        })}
      </div>

      {isShared && (
        <div className="pt-3 border-t border-zinc-100 space-y-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-medium text-zinc-700">
                Groups ({sharedGroupIds.length} selected)
              </span>
            </div>
            {groups.length === 0 ? (
              <p className="text-[11px] text-zinc-500">
                No groups created yet. Authorized members can create groups in Settings.
              </p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {groups.map((g) => {
                  const selected = sharedGroupIds.includes(g.id);
                  return (
                    <button
                      key={g.id}
                      type="button"
                      onClick={() => toggleGroup(g.id)}
                      className={`px-2.5 py-1 rounded-full border text-xs transition-colors cursor-pointer ${
                        selected
                          ? "border-zinc-900 bg-zinc-900 text-white"
                          : "border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300"
                      }`}
                    >
                      {g.name}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-medium text-zinc-700">
                Users ({sharedUserIds.length} selected)
              </span>
              {members.length > 5 && (
                <input
                  type="text"
                  value={userSearch}
                  onChange={(e) => setUserSearch(e.target.value)}
                  placeholder="Filter by name or email..."
                  className="h-7 px-2.5 rounded border border-zinc-200 text-xs text-zinc-800 bg-white focus:outline-none focus:border-zinc-400"
                />
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {filteredMembers.map((m) => {
                const selected = sharedUserIds.includes(m.user_id);
                return (
                  <button
                    key={m.user_id}
                    type="button"
                    onClick={() => toggleUser(m.user_id)}
                    className={`px-2.5 py-1 rounded-full border text-xs transition-colors cursor-pointer ${
                      selected
                        ? "border-zinc-900 bg-zinc-900 text-white"
                        : "border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300"
                    }`}
                  >
                    {m.full_name ? `${m.full_name} (${m.email})` : m.email}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
