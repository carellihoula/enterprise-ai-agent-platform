"use client";

import React, { useState } from "react";
import { Loader2, ScrollText } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { downloadAuditExport } from "@/lib/auditApi";
import { queryKeys } from "@/lib/queryKeys";
import { useViewState } from "@/lib/viewStateStore";
import { useAuditActors, useAuditLog } from "@/hooks/useAuditLog";
import type { AuditFilterState } from "@/types/audit";
import { AuditEventRow, AuditFilters } from "./audit";

const DEFAULT_FILTERS: AuditFilterState = { family: "all", actorId: "all", period: "30d" };

interface WorkspaceAuditTabProps {
  workspaceId: string;
}

/**
 * The workspace's audit log: who did what and when, filtered by kind of action, person and
 * period, loaded page by page, and exported as CSV or JSON.
 *
 * Returns:
 *   React.ReactElement: The tab content.
 */
export const WorkspaceAuditTab: React.FC<WorkspaceAuditTabProps> = ({ workspaceId }) => {
  const queryClient = useQueryClient();
  // [Stable Keys] Filters outlive navigation so the cached pages show again on return
  const [filters, setFilters] = useViewState<AuditFilterState>(`audit-filters:${workspaceId}`, DEFAULT_FILTERS);
  const log = useAuditLog(workspaceId, filters);
  const actors = useAuditActors(workspaceId);
  const [exporting, setExporting] = useState<"csv" | "json" | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const runExport = async (format: "csv" | "json") => {
    setExporting(format);
    setExportError(null);
    try {
      await downloadAuditExport(workspaceId, filters, format);
      // [Self-Recording] The export is itself an audit event: show it at the top
      void queryClient.invalidateQueries({ queryKey: [...queryKeys.workspace(workspaceId), "audit-logs"] });
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Export failed.");
    } finally {
      setExporting(null);
    }
  };

  const error = exportError ?? (log.error instanceof Error ? log.error.message : null);

  return (
    <div className="space-y-3">
      <AuditFilters
        filters={filters}
        actors={actors.data ?? []}
        exporting={exporting}
        onChange={setFilters}
        onExport={(format) => void runExport(format)}
      />
      {error && <div className="p-2.5 rounded-md bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>}

      <div
        className={`border border-zinc-200 rounded-lg divide-y divide-zinc-200 bg-white ${log.isPlaceholderData ? "opacity-60" : ""}`}
      >
        {log.isPending ? (
          <div className="p-6 flex justify-center">
            <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />
          </div>
        ) : log.events.length === 0 ? (
          <div className="p-6 text-xs text-zinc-500 text-center flex flex-col items-center gap-2">
            <ScrollText className="w-4 h-4 text-zinc-400" />
            <span>No events match these filters.</span>
          </div>
        ) : (
          log.events.map((entry) => <AuditEventRow key={entry.id} entry={entry} />)
        )}
      </div>

      {log.hasNextPage && (
        <div className="flex justify-center">
          <Button
            variant="outline"
            size="sm"
            className="text-xs gap-1.5"
            disabled={log.isFetchingNextPage}
            onClick={() => void log.fetchNextPage()}
          >
            {log.isFetchingNextPage && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Load older events
          </Button>
        </div>
      )}
    </div>
  );
};
