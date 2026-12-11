import React, { useState } from "react";
import { History, Loader2, Trash2 } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/toast";
import { useAgentVersions } from "@/hooks/useAgentVersions";
import { DRAFT_REF, type AgentVersionSummary } from "@/types/version";
import { ConfirmActionDialog, type PendingAction } from "./ConfirmActionDialog";
import { VersionCompare } from "./VersionCompare";
import { VersionRow } from "./VersionRow";

interface VersionsPanelProps {
  agentId: string;
  /** "Agent" or "Sub-agent", for the texts. */
  entityLabel: string;
  onAgentChanged?: (agentId: string) => void | Promise<void>;
  /** Called after restore or discard replaced the draft, so the form reloads it. */
  onDraftReplaced?: (agentId: string) => void | Promise<void>;
}

/**
 * Version history of an agent: which version is live, rollback, restore into the draft,
 * discard of draft changes, and comparison of any two versions or the draft.
 */
export const VersionsPanel: React.FC<VersionsPanelProps> = ({
  agentId,
  entityLabel,
  onAgentChanged,
  onDraftReplaced,
}) => {
  const versions = useAgentVersions(agentId, { onAgentChanged, onDraftReplaced });
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [compare, setCompare] = useState<{ base: string; target: string } | null>(null);

  const runPending = async (action: PendingAction) => {
    try {
      await action.run();
      setPending(null);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "The action failed.", "Versioning");
    }
  };

  const keepWarnings = (result: { warnings: string[] }) => setWarnings(result.warnings);

  const askMakeLive = (v: AgentVersionSummary) =>
    setPending({
      title: `Make v${v.number} live?`,
      description: `Chat users get v${v.number} from their next message. The draft is not changed.`,
      confirmLabel: `Make v${v.number} live`,
      run: () => versions.activate(v.id),
    });

  const askRestore = (v: AgentVersionSummary) =>
    setPending({
      title: `Restore v${v.number} into the draft?`,
      description: `The draft is replaced by the configuration of v${v.number}. Chat users keep the live version until you publish.`,
      confirmLabel: "Restore to draft",
      run: () => versions.restore(v.id).then(keepWarnings),
    });

  const askDiscard = () =>
    setPending({
      title: "Discard draft changes?",
      description: `The draft goes back to the live version v${versions.data?.active_version_number}. Unpublished edits are lost.`,
      confirmLabel: "Discard changes",
      run: () => versions.discard().then(keepWarnings),
    });

  if (versions.isLoading) {
    return (
      <div className="flex items-center gap-2 text-xs text-zinc-500 py-10 justify-center">
        <Loader2 className="w-4 h-4 animate-spin" /> Loading versions…
      </div>
    );
  }
  const data = versions.data;
  if (!data || data.versions.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-zinc-300 p-8 text-center space-y-2">
        <History className="w-5 h-5 text-zinc-400 mx-auto" />
        <p className="text-xs font-medium text-zinc-800">No published version yet</p>
        <p className="text-[12px] text-zinc-500 max-w-md mx-auto">
          Until you publish, chat users get the draft and every saved edit applies at once.
          Publish to freeze a version: later edits then stay in the draft until the next publish.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-xs text-zinc-700 mr-auto">
          Chat users get <span className="font-mono font-semibold">v{data.active_version_number}</span>.
          {data.has_unpublished_changes
            ? " The draft has changes they do not get yet."
            : " The draft matches it."}
        </p>
        {data.has_unpublished_changes && (
          <>
            <Button
              variant="outline"
              size="sm"
              className="h-7 text-[12px] gap-1"
              onClick={() => setCompare({ base: data.active_version_id ?? DRAFT_REF, target: DRAFT_REF })}
            >
              Review draft changes
            </Button>
            <Button variant="outline" size="sm" className="h-7 text-[12px] gap-1" onClick={askDiscard}>
              <Trash2 className="w-3 h-3" /> Discard draft changes
            </Button>
          </>
        )}
      </div>

      {warnings.length > 0 && (
        <Alert className="py-2 px-3 text-[12px]">{warnings.join(" ")}</Alert>
      )}

      {compare && (
        <VersionCompare
          agentId={agentId}
          versions={data.versions}
          baseRef={compare.base}
          targetRef={compare.target}
          onChangeBase={(base) => setCompare({ ...compare, base })}
          onChangeTarget={(target) => setCompare({ ...compare, target })}
        />
      )}

      <ul className="divide-y divide-zinc-100 rounded-lg border border-zinc-200">
        {data.versions.map((v) => (
          <VersionRow
            key={v.id}
            version={v}
            disabled={versions.isBusy}
            onCompare={(row) => setCompare({ base: row.id, target: DRAFT_REF })}
            onMakeLive={askMakeLive}
            onRestore={askRestore}
          />
        ))}
      </ul>
      <p className="text-[12px] text-zinc-400">
        {entityLabel} versions are immutable. Credentials, avatar and sharing are not versioned.
      </p>

      <ConfirmActionDialog
        action={pending}
        isRunning={versions.isBusy}
        onCancel={() => setPending(null)}
        onConfirm={runPending}
      />
    </div>
  );
};
