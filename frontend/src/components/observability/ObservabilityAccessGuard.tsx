"use client";

import React from "react";
import { PermissionGuard } from "@/components/auth/PermissionGuard";

export const OBSERVABILITY_READ_PERMISSION = "observability:read";

interface ObservabilityAccessGuardProps {
  children: React.ReactNode;
}

/**
 * Renders observability pages only for roles allowed to read workspace-wide usage,
 * instead of letting every query fail with a 403.
 */
export function ObservabilityAccessGuard({ children }: ObservabilityAccessGuardProps) {
  return (
    <PermissionGuard permission={OBSERVABILITY_READ_PERMISSION} feature="Workspace usage and traces">
      {children}
    </PermissionGuard>
  );
}
