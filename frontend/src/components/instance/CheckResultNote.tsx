"use client";

import React from "react";
import { CircleCheck, CircleX } from "lucide-react";
import type { CheckResult } from "@/types/instance";

interface CheckResultNoteProps {
  result: CheckResult | null;
}

/**
 * Inline outcome of a save or a connection test.
 *
 * Args:
 *   result (CheckResult | null): Outcome to show, nothing when null.
 *
 * Returns:
 *   React.ReactElement | null: The note.
 */
export const CheckResultNote: React.FC<CheckResultNoteProps> = ({ result }) => {
  if (!result) return null;
  const Icon = result.ok ? CircleCheck : CircleX;
  return (
    <p
      className={`flex items-start gap-1.5 text-xs ${result.ok ? "text-emerald-700" : "text-red-700"}`}
    >
      <Icon className="w-3.5 h-3.5 mt-0.5 shrink-0" />
      <span className="break-all">{result.message}</span>
    </p>
  );
};
