"use client";

import React from "react";
import { Check, Link2, RotateCcw, Trash2, UserX } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { InstanceUser } from "@/types/instance";

interface InstanceUserRowProps {
  user: InstanceUser;
  /** The signed-in administrator's own account: it cannot be deactivated from here. */
  isSelf: boolean;
  linkCopied: boolean;
  busy: boolean;
  onCopyResetLink: (user: InstanceUser) => void;
  onDeactivate: (user: InstanceUser) => void;
  onReactivate: (user: InstanceUser) => void;
  /** Offered once the account is deactivated: deletion is the second step. */
  onDelete: (user: InstanceUser) => void;
}

/**
 * One account of the instance, with its sign-in method and the actions an administrator can
 * take: hand over a reset link, deactivate it when the person leaves, then reactivate or
 * delete it.
 */
export const InstanceUserRow: React.FC<InstanceUserRowProps> = ({
  user,
  isSelf,
  linkCopied,
  busy,
  onCopyResetLink,
  onDeactivate,
  onReactivate,
  onDelete,
}) => (
  <div className="flex items-center justify-between gap-3 py-2 border-b border-zinc-100 last:border-0">
    <div className="min-w-0">
      <div className={`text-xs font-medium truncate ${user.is_active ? "text-zinc-900" : "text-zinc-400 line-through"}`}>
        {user.full_name || user.email}
      </div>
      <div className="text-xs text-zinc-500 truncate">{user.email}</div>
    </div>
    <div className="flex items-center gap-2 shrink-0">
      {user.is_admin && <Badge variant="secondary" className="text-[11px]">Admin</Badge>}
      {!user.is_active && (
        <Badge variant="outline" className="text-[11px] border-amber-200 bg-amber-50 text-amber-800">
          Deactivated
        </Badge>
      )}
      {user.auth_provider === "local" ? (
        user.is_active && (
          <Button variant="outline" size="sm" className="text-xs gap-1.5" disabled={busy} onClick={() => onCopyResetLink(user)}>
            {linkCopied ? <Check className="w-3.5 h-3.5" /> : <Link2 className="w-3.5 h-3.5" />}
            {linkCopied ? "Link copied" : "Copy reset link"}
          </Button>
        )
      ) : (
        <Badge variant="outline" className="text-[11px] capitalize">{user.auth_provider}</Badge>
      )}
      {user.is_active ? (
        !isSelf && (
          <Button
            variant="outline"
            size="sm"
            className="text-xs gap-1.5 text-red-700 hover:text-red-800"
            disabled={busy}
            onClick={() => onDeactivate(user)}
          >
            <UserX className="w-3.5 h-3.5" />
            Deactivate
          </Button>
        )
      ) : (
        <>
          <Button variant="outline" size="sm" className="text-xs gap-1.5" disabled={busy} onClick={() => onReactivate(user)}>
            <RotateCcw className="w-3.5 h-3.5" />
            Reactivate
          </Button>
          <Button
            variant="outline"
            size="sm"
            className="text-xs gap-1.5 text-red-700 hover:text-red-800"
            disabled={busy}
            onClick={() => onDelete(user)}
          >
            <Trash2 className="w-3.5 h-3.5" />
            Delete
          </Button>
        </>
      )}
    </div>
  </div>
);
