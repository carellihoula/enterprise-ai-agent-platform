"use client";

import React from "react";
import { Label } from "@/components/ui/label";

interface SettingsFieldProps {
  label: string;
  hint?: string;
  children: React.ReactNode;
}

/**
 * Labelled form row used by the instance settings forms.
 *
 * Args:
 *   label (string): Field name.
 *   hint (string | undefined): Short help shown under the control.
 *   children (React.ReactNode): The control.
 *
 * Returns:
 *   React.ReactElement: The labelled row.
 */
export const SettingsField: React.FC<SettingsFieldProps> = ({ label, hint, children }) => (
  <div className="space-y-1.5">
    <Label className="text-xs text-zinc-700">{label}</Label>
    {children}
    {hint && <p className="text-[11px] text-zinc-500">{hint}</p>}
  </div>
);
