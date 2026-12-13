import React, { useMemo } from "react";
import { FileText, Loader2, SlidersHorizontal } from "lucide-react";
import { useAgentVersionDetail } from "@/hooks/useAgentVersions";
import type { AgentVersionDetail, AgentVersionSummary } from "@/types/version";
import { CompareBar } from "./CompareBar";
import { ConfigChangesList } from "./ConfigChangesList";
import { DiffFile } from "./DiffFile";
import { PromptDiff } from "./PromptDiff";
import { configChanges, diffLines, diffStat, foldUnchanged, settingLines } from "./versionDiff";

interface VersionCompareProps {
  agentId: string;
  versions: AgentVersionSummary[];
  baseRef: string;
  targetRef: string;
  onChangeBase: (ref: string) => void;
  onChangeTarget: (ref: string) => void;
}

/**
 * Builds both "files" of the diff: the settings and the instructions.
 */
function buildDiff(base: AgentVersionDetail, target: AgentVersionDetail) {
  const settings = settingLines(configChanges(base, target));
  const instructions = diffLines(
    String(base.config.instructions ?? ""),
    String(target.config.instructions ?? "")
  );
  return {
    settings,
    settingsStat: diffStat(settings),
    instructionRows: foldUnchanged(instructions),
    instructionsStat: diffStat(instructions),
  };
}

/**
 * Compares two versions (or a version and the draft) the way GitHub compares branches:
 * a summary, then one collapsible file for the settings and one for the instructions.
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
  const diff = useMemo(
    () => (base.data && target.data ? buildDiff(base.data, target.data) : null),
    [base.data, target.data]
  );

  let body: React.ReactNode;
  if (base.error || target.error) {
    body = (
      <p className="text-[12px] text-rose-600">
        {(base.error ?? target.error)?.message || "Could not load the versions."}
      </p>
    );
  } else if (!diff) {
    body = (
      <div className="flex items-center gap-2 text-[12px] text-zinc-500">
        <Loader2 className="w-3.5 h-3.5 animate-spin" /> Loading…
      </div>
    );
  } else {
    const hasSettings = diff.settings.length > 0;
    const hasInstructions = diff.instructionsStat.added + diff.instructionsStat.removed > 0;
    const files = Number(hasSettings) + Number(hasInstructions);
    const added = diff.settingsStat.added + diff.instructionsStat.added;
    const removed = diff.settingsStat.removed + diff.instructionsStat.removed;
    body =
      files === 0 ? (
        <div className="rounded-md border border-[#d0d7de] px-4 py-8 text-center">
          <p className="text-sm font-semibold text-zinc-900">There isn&apos;t anything to compare.</p>
          <p className="mt-1 text-xs text-zinc-500">Both sides have the same configuration.</p>
        </div>
      ) : (
        <>
          <p className="text-xs text-zinc-600">
            Showing <strong>{files} changed {files === 1 ? "file" : "files"}</strong> with{" "}
            <strong className="text-[#1a7f37]">
              {added} {added === 1 ? "addition" : "additions"}
            </strong>{" "}
            and{" "}
            <strong className="text-[#d1242f]">
              {removed} {removed === 1 ? "deletion" : "deletions"}
            </strong>
            .
          </p>
          {hasSettings && (
            <DiffFile icon={SlidersHorizontal} title="settings" {...diff.settingsStat}>
              <ConfigChangesList lines={diff.settings} />
            </DiffFile>
          )}
          {hasInstructions && (
            <DiffFile icon={FileText} title="instructions.md" {...diff.instructionsStat}>
              <PromptDiff key={`${baseRef}:${targetRef}`} rows={diff.instructionRows} />
            </DiffFile>
          )}
        </>
      );
  }

  return (
    <section className="space-y-3">
      <CompareBar
        versions={versions}
        baseRef={baseRef}
        targetRef={targetRef}
        onChangeBase={onChangeBase}
        onChangeTarget={onChangeTarget}
      />
      {body}
    </section>
  );
};
