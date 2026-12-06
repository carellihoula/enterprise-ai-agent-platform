"use client";

import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Check, Link2, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { createResetLink, listInstanceUsers } from "@/lib/instanceApi";
import { queryKeys } from "@/lib/queryKeys";
import { SettingsSection } from "./SettingsSection";

/**
 * Every account of the instance, with a way to hand over a password reset link.
 *
 * Returns:
 *   React.ReactElement: The accounts section.
 */
export const InstanceUsersList: React.FC = () => {
  const { data: users = [], error } = useQuery({
    queryKey: queryKeys.instanceUsers(),
    queryFn: listInstanceUsers,
  });
  const [copiedFor, setCopiedFor] = useState<string | null>(null);
  const reset = useMutation({
    mutationFn: createResetLink,
    onSuccess: async (link, userId) => {
      await navigator.clipboard.writeText(link.url);
      setCopiedFor(userId);
      setTimeout(() => setCopiedFor(null), 2500);
    },
  });
  const failure = (reset.error ?? error) as Error | null;

  return (
    <SettingsSection
      icon={Users}
      title="Accounts"
      description="People with an account on this instance. A reset link is valid for 24 hours and can be used once."
    >
      {failure && <p className="text-xs text-red-700">{failure.message}</p>}
      <div>
        {users.map((user) => (
          <div
            key={user.id}
            className="flex items-center justify-between gap-3 py-2 border-b border-zinc-100 last:border-0"
          >
            <div className="min-w-0">
              <div className="text-xs font-medium text-zinc-900 truncate">
                {user.full_name || user.email}
              </div>
              <div className="text-xs text-zinc-500 truncate">{user.email}</div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {user.is_admin && <Badge variant="secondary" className="text-[10px]">Admin</Badge>}
              {!user.is_active && <Badge variant="outline" className="text-[10px]">Disabled</Badge>}
              {user.auth_provider === "local" ? (
                <Button
                  variant="outline"
                  size="sm"
                  className="text-xs gap-1.5"
                  disabled={reset.isPending}
                  onClick={() => reset.mutate(user.id)}
                >
                  {copiedFor === user.id ? <Check className="w-3.5 h-3.5" /> : <Link2 className="w-3.5 h-3.5" />}
                  {copiedFor === user.id ? "Link copied" : "Copy reset link"}
                </Button>
              ) : (
                <Badge variant="outline" className="text-[10px] capitalize">{user.auth_provider}</Badge>
              )}
            </div>
          </div>
        ))}
      </div>
    </SettingsSection>
  );
};
