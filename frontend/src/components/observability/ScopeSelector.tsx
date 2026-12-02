"use client";

import React from "react";
import { Building2, User, Users } from "lucide-react";
import { Combobox } from "@/components/ui/combobox";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ScopeOption } from "@/hooks/useScopeOptions";
import { UsageScope } from "@/types/observability";

interface ScopeSelectorProps {
  scope: UsageScope;
  users: ScopeOption[];
  groups: ScopeOption[];
  onChange: (scope: UsageScope) => void;
}

const MODES: {
  kind: UsageScope["kind"];
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { kind: "all", label: "General", icon: Building2 },
  { kind: "user", label: "User", icon: User },
  { kind: "group", label: "Group", icon: Users },
];

/**
 * Chooses whose usage the page shows: the whole workspace, one member, or one group.
 */
export const ScopeSelector: React.FC<ScopeSelectorProps> = ({
  scope,
  users,
  groups,
  onChange,
}) => {
  const options = scope.kind === "user" ? users : scope.kind === "group" ? groups : [];

  const selectMode = (kind: UsageScope["kind"]) => {
    if (kind === scope.kind) return;
    if (kind === "all") {
      onChange({ kind: "all" });
      return;
    }
    // [UX] Preselect the first entry so the figures on screen always match the active tab
    const first = (kind === "user" ? users : groups)[0];
    if (first) onChange({ kind, id: first.id });
  };

  return (
    <div className="flex flex-col sm:flex-row sm:items-center gap-2">
      <span className="text-xs font-medium text-zinc-500">Scope</span>
      <TabsList aria-label="Usage scope">
        {MODES.map(({ kind, label, icon: Icon }) => {
          const disabled =
            (kind === "user" && users.length === 0) || (kind === "group" && groups.length === 0);
          return (
            <TabsTrigger
              key={kind}
              active={scope.kind === kind}
              disabled={disabled}
              title={disabled ? `No ${label.toLowerCase()}s in this workspace` : undefined}
              onClick={() => selectMode(kind)}
            >
              <Icon className="w-3.5 h-3.5" />
              {label}
            </TabsTrigger>
          );
        })}
      </TabsList>
      {scope.kind !== "all" && (
        <Combobox
          // [Reset] Remount per mode so an open search never carries over between lists
          key={scope.kind}
          options={options}
          value={scope.id}
          onChange={(id) => onChange({ kind: scope.kind, id })}
          placeholder={scope.kind === "user" ? "Choose a member" : "Choose a group"}
          searchPlaceholder={scope.kind === "user" ? "Search by name or email..." : "Search groups..."}
          emptyText={scope.kind === "user" ? "No member found." : "No group found."}
        />
      )}
    </div>
  );
};
