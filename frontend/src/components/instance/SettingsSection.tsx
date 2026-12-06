"use client";

import React from "react";
import type { LucideIcon } from "lucide-react";
import { Badge } from "@/components/ui/badge";

interface SettingsSectionProps {
  icon: LucideIcon;
  title: string;
  description: string;
  source?: "app" | "env";
  children: React.ReactNode;
}

/**
 * Bordered block grouping one area of the instance settings.
 *
 * Args:
 *   icon (LucideIcon): Section icon.
 *   title (string): Section title.
 *   description (string): One-line explanation.
 *   source ("app" | "env" | undefined): Where the current values come from.
 *   children (React.ReactNode): Section content.
 *
 * Returns:
 *   React.ReactElement: The section.
 */
export const SettingsSection: React.FC<SettingsSectionProps> = ({
  icon: Icon,
  title,
  description,
  source,
  children,
}) => (
  <section className="p-4 rounded-lg border border-zinc-200 bg-white space-y-4">
    <div className="flex items-start justify-between gap-3">
      <div className="space-y-0.5">
        <h2 className="text-sm font-medium text-zinc-900 flex items-center gap-1.5">
          <Icon className="w-4 h-4" />
          {title}
        </h2>
        <p className="text-xs text-zinc-500">{description}</p>
      </div>
      {source === "env" && (
        <Badge variant="outline" className="text-[10px] shrink-0">
          From .env
        </Badge>
      )}
    </div>
    {children}
  </section>
);
