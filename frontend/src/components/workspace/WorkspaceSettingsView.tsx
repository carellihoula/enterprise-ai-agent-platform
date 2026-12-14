"use client";

import React, { useState } from "react";
import { Building2, LogOut, Shield } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth } from "@/contexts/AuthContext";
import { WorkspaceMembersTab } from "./WorkspaceMembersTab";
import { WorkspaceGroupsTab } from "./WorkspaceGroupsTab";
import { WorkspaceApiKeysTab } from "./WorkspaceApiKeysTab";
import { WorkspaceAuditTab } from "./WorkspaceAuditTab";
import { InstanceSettingsTab } from "@/components/instance";

export const WorkspaceSettingsView: React.FC = () => {
  const {
    user,
    workspaces,
    activeWorkspace,
    activeWorkspaceId,
    activeRole,
    hasPermission,
    switchWorkspace,
    logout,
  } = useAuth();

  const [activeSubTab, setActiveSubTab] = useState<"members" | "groups" | "apikeys" | "audit" | "instance">(
    "members",
  );

  if (!user || !activeWorkspaceId || !activeWorkspace) return null;

  const canManageMembers = hasPermission("members:manage");
  const canManageGroups = hasPermission("groups:manage");
  const canManageApiKeys = hasPermission("apikeys:manage");
  const canReadAudit = hasPermission("audit:read");
  // [Workspace Type] Personal workspaces have no collaborators, hence no groups or invites
  const isPersonal = activeWorkspace.plan_tier === "personal";
  const isInstanceAdmin = Boolean(user.is_instance_admin);
  // [Lost Rights] Never leave an admin-only tab selected once the rights are gone
  const shownTab = activeSubTab === "instance" && !isInstanceAdmin ? "members" : activeSubTab;

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-200 pb-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Shield className="w-5 h-5 text-zinc-800" />
            <h1 className="text-xl sm:text-2xl font-bold text-zinc-900 tracking-tight">{activeWorkspace.name}</h1>
            <Badge variant="secondary" className="text-xs capitalize">
              {activeRole}
            </Badge>
            <Badge variant="outline" className="text-xs capitalize">
              {activeWorkspace.plan_tier}
            </Badge>
          </div>
          <p className="text-xs text-zinc-500">
            Signed in as <span className="font-medium text-zinc-700">{user.email}</span>
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={logout} className="gap-1.5 text-xs cursor-pointer">
          <LogOut className="w-3.5 h-3.5" />
          <span>Sign Out</span>
        </Button>
      </div>

      {workspaces.length > 1 && (
        <div className="p-4 rounded-lg border border-zinc-200 bg-white space-y-3">
          <div className="text-xs font-medium text-zinc-700 flex items-center gap-1.5">
            <Building2 className="w-3.5 h-3.5" />
            <span>Switch Organization</span>
          </div>
          <select
            value={activeWorkspaceId}
            onChange={(e) => switchWorkspace(e.target.value)}
            className="w-full h-9 px-2.5 rounded-md border border-zinc-200 bg-white text-xs text-zinc-900"
          >
            {workspaces.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name} ({w.role} · {w.plan_tier})
              </option>
            ))}
          </select>
        </div>
      )}

      <div className="space-y-4 w-full">
        <TabsList>
          <TabsTrigger
            active={shownTab === "members"}
            onClick={() => setActiveSubTab("members")}
          >
            Members &amp; Roles
          </TabsTrigger>
          {!isPersonal && (
            <TabsTrigger
              active={shownTab === "groups"}
              onClick={() => setActiveSubTab("groups")}
            >
              Groups
            </TabsTrigger>
          )}
          {canManageApiKeys && (
            <TabsTrigger
              active={shownTab === "apikeys"}
              onClick={() => setActiveSubTab("apikeys")}
            >
              API Keys
            </TabsTrigger>
          )}
          {canReadAudit && (
            <TabsTrigger
              active={shownTab === "audit"}
              onClick={() => setActiveSubTab("audit")}
            >
              Audit Logs
            </TabsTrigger>
          )}
          {isInstanceAdmin && (
            <TabsTrigger
              active={shownTab === "instance"}
              onClick={() => setActiveSubTab("instance")}
            >
              Instance
            </TabsTrigger>
          )}
        </TabsList>

        {shownTab === "members" && (
          <WorkspaceMembersTab
            workspaceId={activeWorkspaceId}
            currentUserId={user.id}
            canManageMembers={canManageMembers}
            allowInvitations={!isPersonal}
          />
        )}

        {shownTab === "groups" && !isPersonal && (
          <WorkspaceGroupsTab
            workspaceId={activeWorkspaceId}
            canManageGroups={canManageGroups}
          />
        )}

        {shownTab === "apikeys" && canManageApiKeys && (
          <WorkspaceApiKeysTab workspaceId={activeWorkspaceId} />
        )}

        {shownTab === "audit" && canReadAudit && (
          <WorkspaceAuditTab workspaceId={activeWorkspaceId} />
        )}

        {shownTab === "instance" && isInstanceAdmin && <InstanceSettingsTab />}
      </div>
    </div>
  );
};
