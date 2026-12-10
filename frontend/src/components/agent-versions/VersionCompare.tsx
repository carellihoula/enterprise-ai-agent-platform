import React, { useMemo } from "react";
import { Loader2 } from "lucide-react";
import { useAgentVersionDetail } from "@/hooks/useAgentVersions";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { DRAFT_REF, type AgentVersionSummary } from "@/types/version";
import { ConfigChangesList } from "./ConfigChangesList";
import { PromptDiff } from "./PromptDiff";
import { configChanges } from "./versionDiff";

interface VersionCompareProps {
  agentId: string;
  versions: AgentVersionSummary[];
  baseRef: string;
  targetRef: string;
  onChangeBase: (ref: string) => void;
  onChangeTarget: (ref: string) => void;
}

/**
 * Picker for one side of the comparison: any version, or the draft.
 */
const RefSelect: React.FC<{
  label: string;
  value: string;
  versions: AgentVersionSummary[];
  onChange: (ref: string) => void;
}> = ({ label, value, versions, onChange }) => (
  <label className="flex items-center gap-2 text-[11px] text-zinc-500">
    {label}
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger className="h-7 w-44 text-xs">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={DRAFT_REF} className="text-xs">
          Draft
        </SelectItem>
        {versions.map((v) => (
          <SelectItem key={v.id} value={v.id} className="text-xs">
            v{v.number}
            {v.is_active ? " (live)" : ""}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  </label>
);

/**
 * Compares two versions (or a version and the draft): changed settings, then the
 * instructions line by line.
 */
export const VersionCompare: React.FC<VersionCompareProps> = ({
  agentId,
  versions,
  baseRef,
  targetRef,
  onChangeBase,
  onChangeTarget,
}) => {
  const base = useAgentVersionDetail(agentId, baseRef);
  const target = useAgentVersionDetail(agentId, targetRef);
  const changes = useMemo(
    () => (base.data && target.data ? configChanges(base.data, target.data) : []),
    [base.data, target.data]
  );

  return (
    <section className="space-y-3 rounded-lg border border-zinc-200 p-4">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="text-xs font-semibold text-zinc-900 mr-auto">Compare</h3>
        <RefSelect label="From" value={baseRef} versions={versions} onChange={onChangeBase} />
        <RefSelect label="To" value={targetRef} versions={versions} onChange={onChangeTarget} />
      </div>
      {base.error || target.error ? (
        <p className="text-[11px] text-rose-600">
          {(base.error ?? target.error)?.message || "Could not load the versions."}
        </p>
      ) : !base.data || !target.data ? (
        <div className="flex items-center gap-2 text-[11px] text-zinc-500">
          <Loader2 className="w-3.5 h-3.5 animate-spin" /> Loading…
        </div>
      ) : (
        <>
          <ConfigChangesList changes={changes} />
          <div className="space-y-1.5">
            <h4 className="text-[11px] font-medium text-zinc-700">Instructions</h4>
            <PromptDiff
              before={String(base.data.config.instructions ?? "")}
              after={String(target.data.config.instructions ?? "")}
            />
          </div>
        </>
      )}
    </section>
  );
};
