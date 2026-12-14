"use client";

import React from "react";
import { Download, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { AuditActor, AuditFilterState, AuditPeriod } from "@/types/audit";
import { AUDIT_FAMILIES } from "./auditLabels";

const PERIODS: ReadonlyArray<{ value: AuditPeriod; label: string }> = [
  { value: "24h", label: "Last 24 hours" },
  { value: "7d", label: "Last 7 days" },
  { value: "30d", label: "Last 30 days" },
  { value: "90d", label: "Last 90 days" },
  { value: "all", label: "All time" },
];

interface AuditFiltersProps {
  filters: AuditFilterState;
  actors: AuditActor[];
  /** Format being exported, to show a spinner on its button. */
  exporting: "csv" | "json" | null;
  onChange: (next: AuditFilterState) => void;
  onExport: (format: "csv" | "json") => void;
}

/**
 * Filters of the audit log (kind of action, person, period) and the export buttons, which
 * download exactly what the filters show.
 */
export const AuditFilters: React.FC<AuditFiltersProps> = ({ filters, actors, exporting, onChange, onExport }) => (
  <div className="flex flex-wrap items-center gap-2">
    <Select value={filters.family} onValueChange={(family) => onChange({ ...filters, family })}>
      <SelectTrigger className="w-[190px] h-8 bg-white text-xs" aria-label="Kind of action">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">All actions</SelectItem>
        {AUDIT_FAMILIES.map((f) => (
          <SelectItem key={f.value} value={f.value}>
            {f.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
    <Select value={filters.actorId} onValueChange={(actorId) => onChange({ ...filters, actorId })}>
      <SelectTrigger className="w-[190px] h-8 bg-white text-xs" aria-label="Person">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">Everyone</SelectItem>
        {actors.map((a) => (
          <SelectItem key={a.id} value={a.id}>
            {a.name || a.email}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
    <Select value={filters.period} onValueChange={(period) => onChange({ ...filters, period: period as AuditPeriod })}>
      <SelectTrigger className="w-[150px] h-8 bg-white text-xs" aria-label="Period">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {PERIODS.map((p) => (
          <SelectItem key={p.value} value={p.value}>
            {p.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
    <div className="ml-auto flex items-center gap-2">
      {(["csv", "json"] as const).map((format) => (
        <Button
          key={format}
          variant="outline"
          size="sm"
          className="h-8 text-xs gap-1.5"
          disabled={exporting !== null}
          onClick={() => onExport(format)}
        >
          {exporting === format ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
          {format.toUpperCase()}
        </Button>
      ))}
    </div>
  </div>
);
