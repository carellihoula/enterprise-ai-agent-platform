"use client";

import React, { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import type { AuditLogEntry } from "@/types/audit";
import { actionLabel, isSensitiveAction } from "./auditLabels";

/** Metadata keys that name what the action was about, in order of preference. */
const SUBJECT_KEYS = ["name", "email", "filename", "tool", "knowledge_base"] as const;

const subjectOf = (entry: AuditLogEntry): string | null => {
  for (const key of SUBJECT_KEYS) {
    const value = entry.metadata_json[key];
    if (typeof value === "string" && value) return value;
  }
  return null;
};

const formatValue = (value: unknown): string =>
  value === null || value === undefined ? "none" : typeof value === "object" ? JSON.stringify(value) : String(value);

/**
 * One event: who did what, on what and when. Clicking it shows the recorded details, the
 * IP address and the raw identifiers.
 */
export const AuditEventRow: React.FC<{ entry: AuditLogEntry }> = ({ entry }) => {
  const [open, setOpen] = useState(false);
  const subject = subjectOf(entry);
  const who = entry.actor_name || entry.actor_email || (entry.actor_user_id ? "Deleted account" : "System");
  const details: Array<[string, unknown]> = [
    ...Object.entries(entry.metadata_json),
    ["action", entry.action],
    ["ip_address", entry.ip_address],
    ["resource", entry.resource_type ? `${entry.resource_type} ${entry.resource_id ?? ""}`.trim() : null],
    ["actor", entry.actor_email ? `${entry.actor_email} (${entry.actor_user_id})` : entry.actor_user_id],
  ];
  const Chevron = open ? ChevronDown : ChevronRight;

  return (
    <div className="text-xs">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full p-3 flex items-center gap-3 text-left hover:bg-zinc-50 cursor-pointer"
        aria-expanded={open}
      >
        <Chevron className="w-3.5 h-3.5 text-zinc-400 shrink-0" />
        <div className="min-w-0 flex-1">
          <div className="truncate">
            <span className="font-medium text-zinc-900">{who}</span>{" "}
            <span className={isSensitiveAction(entry.action) ? "text-red-700" : "text-zinc-700"}>
              {actionLabel(entry.action).toLowerCase()}
            </span>
            {subject && <span className="text-zinc-500"> · {subject}</span>}
          </div>
        </div>
        <time className="text-[12px] text-zinc-400 shrink-0" dateTime={entry.created_at}>
          {new Date(entry.created_at).toLocaleString()}
        </time>
      </button>
      {open && (
        <dl className="px-9 pb-3 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-[12px]">
          {details.map(([key, value]) => (
            <React.Fragment key={key}>
              <dt className="text-zinc-500">{key.replace(/_/g, " ")}</dt>
              <dd className="font-mono text-zinc-800 break-all">{formatValue(value)}</dd>
            </React.Fragment>
          ))}
        </dl>
      )}
    </div>
  );
};
