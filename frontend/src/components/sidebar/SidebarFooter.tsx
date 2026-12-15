"use client";

import React from "react";
import { useAuth } from "@/contexts/AuthContext";
import { cn } from "@/lib/utils";

interface SidebarFooterProps {
  onOpenProfile: () => void;
  isProfileActive?: boolean;
}

/**
 * Bottom section of Sidebar displaying the authenticated user's avatar and name
 * (linking to the profile page) and version attribution.
 */
export const SidebarFooter: React.FC<SidebarFooterProps> = ({
  onOpenProfile,
  isProfileActive = false,
}) => {
  const { user, activeWorkspace } = useAuth();

  const displayName = user?.full_name || user?.email || "User";
  const initials = displayName
    .split(/[\s@._-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || "")
    .join("");

  return (
    <div className="p-3 border-t border-zinc-200 space-y-2 shrink-0">
      <button
        type="button"
        onClick={onOpenProfile}
        title="Open user profile"
        className={cn(
          "w-full min-w-0 flex items-center gap-2.5 px-2 py-1.5 rounded-md border text-left transition-colors cursor-pointer",
          isProfileActive
            ? "bg-zinc-100 border-zinc-300 text-zinc-900"
            : "bg-white border-zinc-200 hover:bg-zinc-100 text-zinc-800"
        )}
      >
        <div className="w-6 h-6 rounded-full bg-zinc-900 text-white flex items-center justify-center font-medium text-[12px] shrink-0">
          {initials || "U"}
        </div>
        <span className="text-xs font-medium truncate">{displayName}</span>
      </button>

      <div className="text-[11px] text-zinc-400 px-1 flex items-center justify-between gap-2">
        <span className="truncate">{activeWorkspace?.name || "Enterprise Cloud"}</span>
        <span className="font-mono text-zinc-500 shrink-0">v{process.env.NEXT_PUBLIC_APP_VERSION}</span>
      </div>
    </div>
  );
};
