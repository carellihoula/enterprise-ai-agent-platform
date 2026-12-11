import React from "react";
import { GitCompareArrows, Radio, Undo2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { AgentVersionSummary } from "@/types/version";
import { SimpleTooltip } from "@/components/ui/tooltip";

interface VersionRowProps {
  version: AgentVersionSummary;
  disabled: boolean;
  onCompare: (version: AgentVersionSummary) => void;
  onMakeLive: (version: AgentVersionSummary) => void;
  onRestore: (version: AgentVersionSummary) => void;
}

const dateFormat = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" });

const formatCost = (usd: number) =>
  usd === 0 ? "$0" : usd < 0.01 ? "<$0.01" : `$${usd.toFixed(2)}`;

/**
 * One version of the history: number, note, author, usage and actions.
 */
export const VersionRow: React.FC<VersionRowProps> = ({
  version,
  disabled,
  onCompare,
  onMakeLive,
  onRestore,
}) => {
  const { metrics } = version;
  return (
    <li className="flex flex-col sm:flex-row sm:items-center gap-3 px-4 py-3">
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold font-mono text-zinc-900">v{version.number}</span>
          {version.is_active && (
            <span className="inline-flex items-center gap-1 text-[11px] font-medium px-1.5 py-0.2 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200">
              <Radio className="w-2.5 h-2.5" /> Live
            </span>
          )}
          <span className="text-[12px] text-zinc-500 truncate">
            {dateFormat.format(new Date(version.created_at))}
            {version.created_by_name ? ` · ${version.created_by_name}` : ""}
          </span>
        </div>
        <p className="text-[12px] text-zinc-700 truncate">{version.note || "No release note"}</p>
        <p className="text-[12px] font-mono text-zinc-500">
          <SimpleTooltip content="Usage of this version; sub-agent costs are counted on each sub-agent">
            <span>
              {metrics.conversations} conversations · {metrics.runs} runs · {formatCost(metrics.cost_usd)}
              {metrics.failed_runs > 0 ? ` · ${metrics.failed_runs} failed` : ""}
            </span>
          </SimpleTooltip>
          <SimpleTooltip content={<span className="font-mono break-all">{version.content_hash}</span>}>
            <span className="ml-2 text-zinc-400">#{version.content_hash.slice(0, 8)}</span>
          </SimpleTooltip>
        </p>
      </div>
      <div className="flex items-center gap-1.5 shrink-0">
        <Button variant="outline" size="sm" className="h-7 text-[12px] gap-1" disabled={disabled} onClick={() => onCompare(version)}>
          <GitCompareArrows className="w-3 h-3" /> Compare
        </Button>
        {!version.is_active && (
          <Button variant="outline" size="sm" className="h-7 text-[12px] gap-1" disabled={disabled} onClick={() => onMakeLive(version)}>
            <Radio className="w-3 h-3" /> Make live
          </Button>
        )}
        <Button variant="outline" size="sm" className="h-7 text-[12px] gap-1" disabled={disabled} onClick={() => onRestore(version)}>
          <Undo2 className="w-3 h-3" /> Restore to draft
        </Button>
      </div>
    </li>
  );
};
