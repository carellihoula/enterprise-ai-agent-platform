"use client";

import React, { useMemo } from "react";
import { useAuth } from "@/contexts/AuthContext";
import { useIsPersonalWorkspace } from "@/hooks/useIsPersonalWorkspace";
import { useObservabilityWindow } from "@/hooks/useObservabilityWindow";
import { useScopeOptions } from "@/hooks/useScopeOptions";
import { useUsageDashboard } from "@/hooks/useUsageDashboard";
import { useViewState } from "@/lib/viewStateStore";
import { BreakdownDimension, UsageScope } from "@/types/observability";
import { BreakdownTable } from "./BreakdownTable";
import { ErrorBanner } from "./ErrorBanner";
import { KpiGrid } from "./KpiGrid";
import { ModelPricingSection } from "./ModelPricingSection";
import { ObservabilityHeader } from "./ObservabilityHeader";
import { ScopeSelector } from "./ScopeSelector";
import { ChartMetric, UsageBarChart } from "./UsageBarChart";

/**
 * Usage dashboard container: cost, tokens, latency, and breakdowns for the workspace,
 * one member, or one group.
 */
export function UsageView() {
  const { activeWorkspaceId } = useAuth();
  // [Navigation] Filters live in the view-state store so returning to the page reuses the
  // same query keys and renders the cached figures instantly
  const viewKey = `usage:${activeWorkspaceId}`;
  const { rangeId, setRangeId, timeWindow, refresh } = useObservabilityWindow(viewKey, "7d");
  const [scope, setScope] = useViewState<UsageScope>(`${viewKey}:scope`, { kind: "all" });
  const [dimension, setDimension] = useViewState<BreakdownDimension>(
    `${viewKey}:dimension`,
    "model",
  );
  const [metric, setMetric] = useViewState<ChartMetric>(`${viewKey}:metric`, "cost");
  const { users, groups } = useScopeOptions();
  // [Workspace Type] A personal workspace has one user: per-user and group views add nothing
  const isPersonal = useIsPersonalWorkspace();

  const scopedWindow = useMemo(() => ({ ...timeWindow, scope }), [timeWindow, scope]);
  // [Relevance] A per-user breakdown is meaningless once a single user is selected
  const effectiveDimension: BreakdownDimension =
    (isPersonal || scope.kind === "user") && dimension === "user" ? "model" : dimension;
  const { summary, timeseries, breakdown, isLoading, isBreakdownLoading, error } =
    useUsageDashboard(scopedWindow, effectiveDimension);

  return (
    <div className="flex-1 overflow-y-auto bg-white p-4 sm:p-6 md:p-8">
      <div className="max-w-6xl mx-auto space-y-6">
        <ObservabilityHeader
          title="Usage"
          description="Cost, tokens, and latency of every LLM call in this workspace."
          rangeId={rangeId}
          onRangeChange={setRangeId}
          onRefresh={refresh}
          isRefreshing={isLoading}
        />
        {!isPersonal && (
          <ScopeSelector scope={scope} users={users} groups={groups} onChange={setScope} />
        )}
        {scope.kind === "group" && (
          <p className="text-[11px] text-zinc-400">
            Group figures cover the current members&apos; usage. A member of several groups is
            counted in each of them.
          </p>
        )}
        {error && <ErrorBanner message={error} />}
        <KpiGrid summary={summary} />
        {summary && summary.estimated_calls > 0 && (
          <p className="text-[11px] text-zinc-400">
            {summary.estimated_calls} calls have estimated token counts because their provider
            did not report usage.
          </p>
        )}
        <UsageBarChart
          points={timeseries}
          bucket={timeWindow.bucket}
          metric={metric}
          onMetricChange={setMetric}
        />
        <BreakdownTable
          rows={breakdown}
          dimension={effectiveDimension}
          onDimensionChange={setDimension}
          isLoading={isBreakdownLoading}
          hideUserDimension={isPersonal || scope.kind === "user"}
          onSelectUser={(userId) => setScope({ kind: "user", id: userId })}
        />
        <ModelPricingSection />
      </div>
    </div>
  );
}
