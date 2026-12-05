"use client";

import React, { useEffect, useState } from "react";
import { Globe, Lock, Search, Users, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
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
 * Allows an agent author or admin to configure agent sharing within an organization workspace.
 * Hidden for personal workspaces where single-user isolation already applies.
 */
export const AgentVisibilitySelector: React.FC<AgentVisibilitySelectorProps> = ({
  visibility,
  setVisibility,
  sharedGroupIds,
  setSharedGroupIds,
  sharedUserIds,
  setSharedUserIds,
}) => {
  const { activeWorkspace, activeWorkspaceId } = useAuth();
  const [groups, setGroups] = useState<WorkspaceGroupDto[]>([]);
  const [members, setMembers] = useState<WorkspaceMemberDto[]>([]);
  const [groupQuery, setGroupQuery] = useState("");
  const [userQuery, setUserQuery] = useState("");

  const isPersonal = !activeWorkspace || activeWorkspace.plan_tier === "personal";

  useEffect(() => {
    if (!activeWorkspaceId || isPersonal) return;
    Promise.all([
      listWorkspaceGroups(activeWorkspaceId).catch(() => []),
      listWorkspaceMembers(activeWorkspaceId).catch(() => []),
    ]).then(([g, m]) => {
      setGroups(g);
      setMembers(m);
    });
  }, [activeWorkspaceId, isPersonal]);

  if (isPersonal) {
    return null;
  }

  const isShared = visibility === "shared" || visibility === "groups";

  const selectedGroups = groups.filter((g) => sharedGroupIds.includes(g.id));
  const selectedMembers = members.filter((m) => sharedUserIds.includes(m.user_id));

  const trimmedGroupQuery = groupQuery.trim().toLowerCase();
  const matchingGroups = trimmedGroupQuery
    ? groups.filter(
        (g) =>
          !sharedGroupIds.includes(g.id) &&
          g.name.toLowerCase().includes(trimmedGroupQuery),
      )
    : [];

  const trimmedUserQuery = userQuery.trim().toLowerCase();
  const matchingMembers = trimmedUserQuery
    ? members.filter(
        (m) =>
          !sharedUserIds.includes(m.user_id) &&
          (m.email.toLowerCase().includes(trimmedUserQuery) ||
            (m.full_name || "").toLowerCase().includes(trimmedUserQuery)),
      )
    : [];

  const addGroup = (groupId: string) => {
    if (!sharedGroupIds.includes(groupId)) {
      setSharedGroupIds([...sharedGroupIds, groupId]);
    }
    setGroupQuery("");
  };

  const removeGroup = (groupId: string) => {
    setSharedGroupIds(sharedGroupIds.filter((id) => id !== groupId));
  };

  const addUser = (userId: string) => {
    if (!sharedUserIds.includes(userId)) {
      setSharedUserIds([...sharedUserIds, userId]);
    }
    setUserQuery("");
  };

  const removeUser = (userId: string) => {
    setSharedUserIds(sharedUserIds.filter((id) => id !== userId));
  };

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
        <div className="pt-3 border-t border-zinc-100 grid md:grid-cols-2 gap-4">
          {/* Groups Search & Selection */}
          <div className="space-y-2">
            <label className="block text-[11px] font-medium text-zinc-700">
              Groups ({selectedGroups.length})
            </label>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-zinc-400 absolute left-2.5 top-2.5 pointer-events-none" />
              <Input
                type="text"
                value={groupQuery}
                onChange={(e) => setGroupQuery(e.target.value)}
                placeholder="Search groups (e.g., RH, Dev)..."
                className="h-8 pl-8 text-xs"
              />
              {trimmedGroupQuery && (
                <div className="absolute z-20 mt-1 w-full rounded-md border border-zinc-200 bg-white shadow-md max-h-40 overflow-y-auto py-1">
                  {matchingGroups.length === 0 ? (
                    <div className="px-3 py-1.5 text-xs text-zinc-500">
                      No matching groups found.
                    </div>
                  ) : (
                    matchingGroups.map((g) => (
                      <button
                        key={g.id}
                        type="button"
                        onClick={() => addGroup(g.id)}
                        className="w-full px-3 py-1.5 text-left text-xs text-zinc-800 hover:bg-zinc-100 flex items-center justify-between cursor-pointer"
                      >
                        <span className="font-medium">{g.name}</span>
                        <span className="text-[11px] text-zinc-400">
                          {g.member_user_ids.length} members
                        </span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
            {selectedGroups.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {selectedGroups.map((g) => (
                  <Badge
                    key={g.id}
                    variant="secondary"
                    className="gap-1 pr-1.5 text-[11px] font-medium"
                  >
                    <span>{g.name}</span>
                    <button
                      type="button"
                      onClick={() => removeGroup(g.id)}
                      aria-label={`Remove group ${g.name}`}
                      className="rounded-full p-0.5 hover:bg-zinc-300/70 cursor-pointer"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </Badge>
                ))}
              </div>
            )}
          </div>

          {/* Users Search & Selection */}
          <div className="space-y-2">
            <label className="block text-[11px] font-medium text-zinc-700">
              Users ({selectedMembers.length})
            </label>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-zinc-400 absolute left-2.5 top-2.5 pointer-events-none" />
              <Input
                type="text"
                value={userQuery}
                onChange={(e) => setUserQuery(e.target.value)}
                placeholder="Search members by name or email..."
                className="h-8 pl-8 text-xs"
              />
              {trimmedUserQuery && (
                <div className="absolute z-20 mt-1 w-full rounded-md border border-zinc-200 bg-white shadow-md max-h-40 overflow-y-auto py-1">
                  {matchingMembers.length === 0 ? (
                    <div className="px-3 py-1.5 text-xs text-zinc-500">
                      No matching members found.
                    </div>
                  ) : (
                    matchingMembers.map((m) => (
                      <button
                        key={m.user_id}
                        type="button"
                        onClick={() => addUser(m.user_id)}
                        className="w-full px-3 py-1.5 text-left text-xs text-zinc-800 hover:bg-zinc-100 flex flex-col cursor-pointer"
                      >
                        <span className="font-medium">{m.full_name || m.email}</span>
                        {m.full_name && (
                          <span className="text-[11px] text-zinc-400">{m.email}</span>
                        )}
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
            {selectedMembers.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {selectedMembers.map((m) => (
                  <Badge
                    key={m.user_id}
                    variant="secondary"
                    className="gap-1 pr-1.5 text-[11px] font-medium"
                  >
                    <span>{m.full_name || m.email}</span>
                    <button
                      type="button"
                      onClick={() => removeUser(m.user_id)}
                      aria-label={`Remove user ${m.email}`}
                      className="rounded-full p-0.5 hover:bg-zinc-300/70 cursor-pointer"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </Badge>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
