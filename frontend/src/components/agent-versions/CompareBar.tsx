import React from "react";
import { ArrowLeft, GitCompareArrows } from "lucide-react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { DRAFT_REF, type AgentVersionSummary } from "@/types/version";
import { FILE_BORDER, FILE_HEADER_BG } from "./diffStyles";

interface CompareBarProps {
  versions: AgentVersionSummary[];
  baseRef: string;
  targetRef: string;
  onChangeBase: (ref: string) => void;
  onChangeTarget: (ref: string) => void;
}

/**
 * Picker for one side of the comparison, styled like GitHub's branch selector.
 */
const RefSelect: React.FC<{
  prefix: string;
  value: string;
  versions: AgentVersionSummary[];
  onChange: (ref: string) => void;
}> = ({ prefix, value, versions, onChange }) => (
  <Select value={value} onValueChange={onChange}>
    <SelectTrigger className="h-7 w-auto gap-1.5 bg-white px-2.5 text-xs font-medium">
      <span className="text-zinc-500 font-normal">{prefix}:</span>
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
);

/**
 * GitHub-style "base ← compare" bar choosing the two sides of the comparison.
 */
export const CompareBar: React.FC<CompareBarProps> = ({
  versions,
  baseRef,
  targetRef,
  onChangeBase,
  onChangeTarget,
}) => (
  <div className={cn("flex flex-wrap items-center gap-2 rounded-md border px-3 py-2", FILE_BORDER, FILE_HEADER_BG)}>
    <GitCompareArrows className="w-4 h-4 text-zinc-500" />
    <RefSelect prefix="base" value={baseRef} versions={versions} onChange={onChangeBase} />
    <ArrowLeft className="w-3.5 h-3.5 text-zinc-500" />
    <RefSelect prefix="compare" value={targetRef} versions={versions} onChange={onChangeTarget} />
  </div>
);
