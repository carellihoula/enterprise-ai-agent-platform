import React, { useState } from "react";
import { Loader2, Save, ShieldAlert, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { ConfirmActionDialog, type PendingAction } from "@/components/agent-versions/ConfirmActionDialog";
import { useEvalDatasetMutations } from "@/hooks/useEvals";
import { judgeOptionValue, useJudgeModelOptions } from "@/hooks/useKnowledgeSettings";
import type { EvalDatasetDetail, EvalDatasetSettings } from "@/types/eval";
import { settingsOf } from "./datasetSettings";

const NO_JUDGE = "none";

interface SettingsPanelProps {
  dataset: EvalDatasetDetail;
  onDeleted: () => void;
}

/**
 * Edits the general settings of a dataset: name, judge model, repetitions and tool safety.
 */
export const SettingsPanel: React.FC<SettingsPanelProps> = ({ dataset, onDeleted }) => {
  const { update, remove } = useEvalDatasetMutations();
  const { options } = useJudgeModelOptions();
  // [Hydration] Seeded once per visit so a background refresh never erases unsaved edits
  const [form, setForm] = useState<EvalDatasetSettings>(() => settingsOf(dataset));
  const [confirm, setConfirm] = useState<PendingAction | null>(null);
  const set = <K extends keyof EvalDatasetSettings>(key: K, value: EvalDatasetSettings[K]) =>
    setForm((prev) => ({ ...prev, [key]: value }));
  const readOnly = !dataset.can_edit;
  // [Criteria Ownership] Criteria are edited on their own tab; always save the stored ones
  const payload = { ...form, criteria: dataset.criteria };
  const dirty = JSON.stringify(payload) !== JSON.stringify(settingsOf(dataset));
  const judgeValue = form.judge ? judgeOptionValue(form.judge) : NO_JUDGE;
  const knownJudge = !form.judge || options.some((option) => option.value === judgeValue);

  return (
    <div className="max-w-2xl space-y-5">
      <div className="space-y-1">
        <Label className="text-xs font-medium text-zinc-700">Name</Label>
        <Input value={form.name} maxLength={200} disabled={readOnly} onChange={(e) => set("name", e.target.value)} className="h-8 text-xs" />
      </div>
      <div className="space-y-1">
        <Label className="text-xs font-medium text-zinc-700">Description</Label>
        <Textarea
          value={form.description ?? ""}
          rows={2}
          maxLength={2000}
          disabled={readOnly}
          onChange={(e) => set("description", e.target.value || null)}
          className="text-xs"
          placeholder="What this dataset covers"
        />
      </div>
      <div className="space-y-1">
        <Label className="text-xs font-medium text-zinc-700">Judge model</Label>
        <Select
          value={knownJudge ? judgeValue : NO_JUDGE}
          disabled={readOnly}
          onValueChange={(value) => set("judge", options.find((o) => o.value === value)?.judge ?? null)}
        >
          <SelectTrigger className="h-8">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={NO_JUDGE} className="text-xs">No judge</SelectItem>
            {options.map((option) => (
              <SelectItem key={option.value} value={option.value} className="text-xs">
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <p className="text-xs text-zinc-400">
          Scores the LLM judge criteria. A model stronger than the agent&apos;s judges more reliably.
          {!knownJudge && form.judge && ` The saved model ${form.judge.model_name} is no longer in Models.`}
        </p>
      </div>
      <div className="space-y-1">
        <Label className="text-xs font-medium text-zinc-700">Attempts per case</Label>
        <Select value={String(form.repetitions)} disabled={readOnly} onValueChange={(v) => set("repetitions", Number(v))}>
          <SelectTrigger className="h-8 w-32">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {[1, 2, 3, 4, 5].map((n) => (
              <SelectItem key={n} value={String(n)} className="text-xs">{n}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <p className="text-xs text-zinc-400">
          Agents are not deterministic: with several attempts, a case passes when most of them pass.
        </p>
      </div>
      <div className="flex items-start justify-between gap-4 rounded-xl border border-zinc-200 px-4 py-3">
        <div>
          <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-800">
            <ShieldAlert className="w-3.5 h-3.5 text-amber-600" /> Allow tools that change data
          </div>
          <p className="mt-0.5 text-xs text-zinc-500">
            Off by default: tools that send, write or delete (including MCP tools not marked
            read-only) are refused during evaluations. Turn on only with test accounts.
          </p>
        </div>
        <Switch
          checked={form.allow_side_effect_tools}
          disabled={readOnly}
          onCheckedChange={(checked) => set("allow_side_effect_tools", checked)}
          aria-label="Allow tools that change data"
        />
      </div>
      {!readOnly && (
        <div className="flex items-center justify-between gap-3 border-t border-zinc-200 pt-4">
          <Button
            variant="ghost"
            size="sm"
            className="text-xs gap-1.5 text-rose-600 hover:text-rose-700"
            onClick={() =>
              setConfirm({
                title: `Delete ${dataset.name}?`,
                description: "Its cases and every run are deleted. This cannot be undone.",
                confirmLabel: "Delete dataset",
                run: () => remove.mutateAsync(dataset.id),
              })
            }
          >
            <Trash2 className="w-3.5 h-3.5" /> Delete dataset
          </Button>
          <div className="flex items-center gap-3">
            {update.error && <span className="text-xs text-rose-600">{update.error.message}</span>}
            <Button
              size="sm"
              className="text-xs gap-1.5"
              disabled={!dirty || !form.name.trim() || update.isPending}
              onClick={() => update.mutate({ id: dataset.id, payload })}
            >
              {update.isPending ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
              Save settings
            </Button>
          </div>
        </div>
      )}
      <ConfirmActionDialog
        action={confirm}
        isRunning={remove.isPending}
        onCancel={() => setConfirm(null)}
        onConfirm={(action) => void action.run().then(() => { setConfirm(null); onDeleted(); }).catch(() => undefined)}
      />
      {remove.error && <p className="text-xs text-rose-600">{remove.error.message}</p>}
    </div>
  );
};
