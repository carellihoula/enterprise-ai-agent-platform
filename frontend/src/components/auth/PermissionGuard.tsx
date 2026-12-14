"use client";

import React from "react";
import { Lock } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { PERMISSION_HOLDERS } from "@/hooks/useNavAccess";

interface PermissionGuardProps {
  /** Permission the page needs; the page renders as is when the role holds it. */
  permission: string | undefined;
  /** What the page holds, as a plural noun for the message (e.g. "Model providers"). */
  feature: string;
  children: React.ReactNode;
}

/**
 * Shows a page only to roles allowed to use it, and a short explanation to the others,
 * instead of letting every request on the page fail with a 403.
 */
export function PermissionGuard({ permission, feature, children }: PermissionGuardProps) {
  const { hasPermission } = useAuth();
  if (!permission || hasPermission(permission)) return <>{children}</>;

  const holders = PERMISSION_HOLDERS[permission] ?? "workspace admins";
  return (
    <div className="flex flex-1 items-center justify-center bg-white p-8">
      <div className="max-w-sm text-center">
        <Lock className="mx-auto h-5 w-5 text-zinc-400" />
        <h2 className="mt-3 text-sm font-semibold text-zinc-900">Access restricted</h2>
        <p className="mt-1 text-xs text-zinc-500">
          {feature} are available to {holders}. Ask a workspace admin if you need access.
        </p>
      </div>
    </div>
  );
}
