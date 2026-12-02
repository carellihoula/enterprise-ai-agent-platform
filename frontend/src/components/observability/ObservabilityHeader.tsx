"use client";

import React from "react";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ObservabilityRangeId } from "@/types/observability";

const RANGE_OPTIONS: { id: ObservabilityRangeId; label: string }[] = [
  { id: "24h", label: "24h" },
  { id: "7d", label: "7 days" },
  { id: "30d", label: "30 days" },
  { id: "90d", label: "90 days" },
];

interface ObservabilityHeaderProps {
  title: string;
  description: string;
  rangeId: ObservabilityRangeId;
  onRangeChange: (rangeId: ObservabilityRangeId) => void;
  onRefresh: () => void;
  isRefreshing: boolean;
}

/**
 * Page header with title, time range selector, and manual refresh.
 */
export const ObservabilityHeader: React.FC<ObservabilityHeaderProps> = ({
  title,
  description,
  rangeId,
  onRangeChange,
  onRefresh,
  isRefreshing,
}) => (
  <div className="flex items-start sm:items-center justify-between gap-4 flex-col sm:flex-row pb-5 border-b border-zinc-200">
    <div>
      <h1 className="text-xl sm:text-2xl font-bold text-zinc-900 tracking-tight">{title}</h1>
      <p className="mt-1 text-xs text-zinc-500">{description}</p>
    </div>
    <div className="flex items-center gap-2">
      <TabsList aria-label="Time range">
        {RANGE_OPTIONS.map((option) => (
          <TabsTrigger
            key={option.id}
            active={rangeId === option.id}
            onClick={() => onRangeChange(option.id)}
          >
            {option.label}
          </TabsTrigger>
        ))}
      </TabsList>
      <Button
        variant="outline"
        size="icon"
        onClick={onRefresh}
        aria-label="Refresh"
        title="Refresh"
      >
        <RefreshCw className={isRefreshing ? "w-4 h-4 animate-spin" : "w-4 h-4"} />
      </Button>
    </div>
  </div>
);
