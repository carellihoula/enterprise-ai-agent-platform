"use client";

import React from "react";
import { Lock } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";

export const OBSERVABILITY_READ_PERMISSION = "observability:read";

interface ObservabilityAccessGuardProps {
  children: React.ReactNode;
}

/**
 * Renders observability pages only for roles allowed to read workspace-wide usage,
 * instead of letting every query fail with a 403.
 */
export function ObservabilityAccessGuard({ children }: ObservabilityAccessGuardProps) {
  const { hasPermission } = useAuth();
  if (hasPermission(OBSERVABILITY_READ_PERMISSION)) return <>{children}</>;

  return (
    <div className="flex-1 flex items-center justify-center bg-white p-8">
      <div className="max-w-sm text-center">
        <Lock className="mx-auto w-5 h-5 text-zinc-400" />
        <h2 className="mt-3 text-sm font-semibold text-zinc-900">Access restricted</h2>
        <p className="mt-1 text-xs text-zinc-500">
          Workspace usage and traces are available to builders, admins, and owners. Ask a
          workspace admin if you need access.
        </p>
      </div>
    </div>
  );
}
