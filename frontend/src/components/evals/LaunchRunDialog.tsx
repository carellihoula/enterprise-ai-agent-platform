import React, { useState } from "react";
import { Loader2, Play, ShieldCheck, ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useAgentVersions } from "@/hooks/useAgentVersions";
import { useEvalRunMutations } from "@/hooks/useEvals";
import type { EvalDatasetDetail } from "@/types/eval";
import { needsJudge } from "./criteriaCatalog";
import { formatCost } from "./evalFormat";

const DRAFT = "draft";

interface LaunchRunDialogProps {
  dataset: EvalDatasetDetail;
  onClose: () => void;
  onLaunched: (runId: string) => void;
}

/**
 * Chooses what to evaluate (the draft or a version), how many attempts, and a cost cap.
 */
export const LaunchRunDialog: React.FC<LaunchRunDialogProps> = ({ dataset, onClose, onLaunched }) => {
  const versions = useAgentVersions(dataset.agent_id);
  const { launch } = useEvalRunMutations();
  const [target, setTarget] = useState(DRAFT);
  const [repetitions, setRepetitions] = useState(dataset.repetitions);
  const [costLimit, setCostLimit] = useState("");
  const [concurrency, setConcurrency] = useState(3);
  const attempts = dataset.case_count * repetitions;
  const estimate = dataset.cost_per_attempt_usd !== null ? dataset.cost_per_attempt_usd * attempts : null;
  const judgeMissing = needsJudge(dataset.criteria) && !dataset.judge;
  const blocked = dataset.case_count === 0 || judgeMissing;

  const submit = () =>
    launch.mutate(
      {
        datasetId: dataset.id,
        payload: { target, repetitions, cost_limit_usd: costLimit ? Number(costLimit) : null, concurrency },
      },
      { onSuccess: (run) => onLaunched(run.id) },
    );

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="text-sm">Run {dataset.name}</DialogTitle>
          <DialogDescription className="text-xs">
            Each case runs as a real conversation, without history or memory. Results are
            compared with the latest run of the live version.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1">
            <Label className="text-xs font-medium text-zinc-700">Evaluate</Label>
            <Select value={target} onValueChange={setTarget}>
              <SelectTrigger className="h-8">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={DRAFT} className="text-xs">Draft (unpublished changes)</SelectItem>
                {(versions.data?.versions ?? []).map((version) => (
                  <SelectItem key={version.id} value={version.id} className="text-xs">
                    v{version.number}
                    {version.is_active ? " (live)" : ""}
                    {version.note ? ` · ${version.note}` : ""}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div className="space-y-1">
              <Label className="text-xs font-medium text-zinc-700">Attempts per case</Label>
              <Select value={String(repetitions)} onValueChange={(v) => setRepetitions(Number(v))}>
                <SelectTrigger className="h-8">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <SelectItem key={n} value={String(n)} className="text-xs">{n}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label className="text-xs font-medium text-zinc-700">In parallel</Label>
              <Select value={String(concurrency)} onValueChange={(v) => setConcurrency(Number(v))}>
                <SelectTrigger className="h-8">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <SelectItem key={n} value={String(n)} className="text-xs">{n}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label className="text-xs font-medium text-zinc-700">Stop above (USD)</Label>
              <Input
                type="number"
                min={0}
                step="0.01"
                value={costLimit}
                onChange={(e) => setCostLimit(e.target.value)}
                placeholder="No limit"
                className="h-8 text-xs"
              />
            </div>
          </div>
          <div className="rounded-lg bg-zinc-50 px-3 py-2 text-xs text-zinc-600">
            {attempts} attempt{attempts === 1 ? "" : "s"} ({dataset.case_count} case
            {dataset.case_count === 1 ? "" : "s"} × {repetitions}).{" "}
            {estimate !== null
              ? `Estimated cost: about ${formatCost(estimate)}, based on the previous run.`
              : "The cost is estimated after a first run."}{" "}
            Run fewer attempts in parallel if the model has a requests-per-minute quota.
          </div>
          <div className="flex items-start gap-1.5 text-xs text-zinc-500">
            {dataset.allow_side_effect_tools ? (
              <>
                <ShieldAlert className="mt-px w-3.5 h-3.5 shrink-0 text-amber-600" />
                Tools that change data are allowed for this dataset.
              </>
            ) : (
              <>
                <ShieldCheck className="mt-px w-3.5 h-3.5 shrink-0 text-emerald-600" />
                Only read-only tools run; the others are refused and reported.
              </>
            )}
          </div>
          {judgeMissing && <p className="text-xs text-rose-600">Choose a judge model in Settings first.</p>}
          {dataset.case_count === 0 && <p className="text-xs text-rose-600">Add at least one case first.</p>}
          {launch.error && <p className="text-xs text-rose-600">{launch.error.message}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" size="sm" className="text-xs" onClick={onClose}>
            Cancel
          </Button>
          <Button size="sm" className="text-xs gap-1.5" disabled={blocked || launch.isPending} onClick={submit}>
            {launch.isPending ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            Start run
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
