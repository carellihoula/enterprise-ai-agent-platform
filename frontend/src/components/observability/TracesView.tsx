"use client";

import React, { useMemo, useState } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CallStatusFilter, LLM_CALLS_PAGE_SIZE, useLlmCalls } from "@/hooks/useLlmCalls";
import { useIsPersonalWorkspace } from "@/hooks/useIsPersonalWorkspace";
import { useObservabilityWindow } from "@/hooks/useObservabilityWindow";
import { useScopeOptions } from "@/hooks/useScopeOptions";
import { useViewState } from "@/lib/viewStateStore";
import { UsageScope } from "@/types/observability";
import { CallsTable } from "./CallsTable";
import { ErrorBanner } from "./ErrorBanner";
import { ObservabilityHeader } from "./ObservabilityHeader";
import { ScopeSelector } from "./ScopeSelector";
import { TraceDialog } from "./TraceDialog";

const STATUS_OPTIONS: { id: CallStatusFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "ok", label: "Succeeded" },
  { id: "error", label: "Failed" },
  { id: "cancelled", label: "Cancelled" },
];

/**
 * Logs & traces container: individual LLM calls with drill-down into turn waterfalls.
 */
export function TracesView() {
  const { activeWorkspaceId } = useAuth();
  // [Navigation] Filters and page survive leaving the page, so cached results show instantly
  const viewKey = `logs:${activeWorkspaceId}`;
  const { rangeId, setRangeId, timeWindow, refresh } = useObservabilityWindow(viewKey, "24h");
  const [statusFilter, setStatusFilter] = useViewState<CallStatusFilter>(
    `${viewKey}:status`,
    "all",
  );
  const [openTraceId, setOpenTraceId] = useState<string | null>(null);
  const [scope, setScope] = useViewState<UsageScope>(`${viewKey}:scope`, { kind: "all" });
  const { users, groups } = useScopeOptions();
  const isPersonal = useIsPersonalWorkspace();
  const scopedWindow = useMemo(() => ({ ...timeWindow, scope }), [timeWindow, scope]);
  const { items, total, page, setPage, isLoading, error } = useLlmCalls(
    viewKey,
    scopedWindow,
    statusFilter,
  );

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="max-w-6xl mx-auto space-y-6">
        <ObservabilityHeader
          title="Logs & Traces"
          description="Every LLM call with its tokens, cost, and latency. Open a trace to see where a turn spent its time."
          rangeId={rangeId}
          onRangeChange={setRangeId}
          onRefresh={refresh}
          isRefreshing={isLoading}
        />
        {!isPersonal && (
          <ScopeSelector scope={scope} users={users} groups={groups} onChange={setScope} />
        )}
        {error && <ErrorBanner message={error} />}
        <TabsList aria-label="Status filter">
          {STATUS_OPTIONS.map((option) => (
            <TabsTrigger
              key={option.id}
              active={statusFilter === option.id}
              onClick={() => setStatusFilter(option.id)}
            >
              {option.label}
            </TabsTrigger>
          ))}
        </TabsList>
        <CallsTable
          items={items}
          total={total}
          page={page}
          pageSize={LLM_CALLS_PAGE_SIZE}
          isLoading={isLoading}
          onPageChange={setPage}
          onOpenTrace={setOpenTraceId}
        />
      </div>
      <TraceDialog traceId={openTraceId} onClose={() => setOpenTraceId(null)} />
    </div>
  );
}
