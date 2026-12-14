import React, { useState } from "react";
import { AlertTriangle, Bot, FileText, Footprints, Loader2, Save } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useEvalDatasetMutations } from "@/hooks/useEvals";
import type { CriterionType, EvalCriterion, EvalDatasetDetail } from "@/types/eval";
import { CRITERIA, FAMILY_LABELS, criterionSpec, needsJudge, newCriterion, type CriterionFamily } from "./criteriaCatalog";
import { CriterionRow } from "./CriterionRow";
import { settingsOf } from "./datasetSettings";

const FAMILY_ICONS: Record<CriterionFamily, React.ComponentType<{ className?: string }>> = {
  output: FileText,
  trajectory: Footprints,
  judge: Bot,
};
const FAMILIES: CriterionFamily[] = ["output", "trajectory", "judge"];

/**
 * Edits the criteria every case of a dataset is scored on, grouped by family.
 */
export const CriteriaPanel: React.FC<{ dataset: EvalDatasetDetail }> = ({ dataset }) => {
  const { update } = useEvalDatasetMutations();
  // [Hydration] Seeded once per visit so a background refresh never erases unsaved edits
  const [criteria, setCriteria] = useState<EvalCriterion[]>(dataset.criteria);
  const dirty = JSON.stringify(criteria) !== JSON.stringify(dataset.criteria);
  const readOnly = !dataset.can_edit;

  const replace = (index: number, next: EvalCriterion) =>
    setCriteria((prev) => prev.map((item, i) => (i === index ? next : item)));
  const expectedCount = {
    withAnswer: dataset.cases.filter((item) => item.expected_output?.trim()).length,
    total: dataset.cases.length,
  };
  const add = (type: string) => setCriteria((prev) => [...prev, newCriterion(type as CriterionType)]);

  return (
    <div className="space-y-4">
      {!readOnly && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Select value="" onValueChange={add}>
            <SelectTrigger className="h-8 w-56">
              <SelectValue placeholder="Add a criterion…" />
            </SelectTrigger>
            <SelectContent>
              {FAMILIES.map((family) => (
                <SelectGroup key={family}>
                  <SelectLabel>{FAMILY_LABELS[family]}</SelectLabel>
                  {CRITERIA.filter((spec) => spec.family === family).map((spec) => (
                    <SelectItem key={spec.type} value={spec.type} className="text-xs">
                      {spec.label}
                    </SelectItem>
                  ))}
                </SelectGroup>
              ))}
            </SelectContent>
          </Select>
          <div className="flex items-center gap-3">
            {update.error && <span className="text-xs text-rose-600">{update.error.message}</span>}
            <Button
              size="sm"
              className="text-xs gap-1.5"
              disabled={!dirty || update.isPending}
              onClick={() => update.mutate({ id: dataset.id, payload: { ...settingsOf(dataset), criteria } })}
            >
              {update.isPending ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
              Save criteria
            </Button>
          </div>
        </div>
      )}
      {needsJudge(criteria) && !dataset.judge && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          <AlertTriangle className="mt-px w-3.5 h-3.5 shrink-0" />
          LLM judge criteria need a judge model: choose one in Settings before running.
        </div>
      )}
      {FAMILIES.map((family) => {
        const Icon = FAMILY_ICONS[family];
        const rows = criteria
          .map((criterion, index) => ({ criterion, index }))
          .filter(({ criterion }) => criterionSpec(criterion.type).family === family);
        if (rows.length === 0) return null;
        return (
          <section key={family} className="rounded-xl border border-zinc-200 bg-white">
            <h3 className="flex items-center gap-1.5 border-b border-zinc-100 px-4 py-2 text-xs font-semibold text-zinc-700">
              <Icon className="w-3.5 h-3.5 text-zinc-500" /> {FAMILY_LABELS[family]}
            </h3>
            <div className="divide-y divide-zinc-100">
              {rows.map(({ criterion, index }) => (
                <CriterionRow
                  key={criterion.id ?? index}
                  criterion={criterion}
                  readOnly={readOnly}
                  expectedCount={expectedCount}
                  onChange={(next) => replace(index, next)}
                  onRemove={() => setCriteria((prev) => prev.filter((_, i) => i !== index))}
                />
              ))}
            </div>
          </section>
        );
      })}
      {criteria.length === 0 && (
        <p className="rounded-xl border border-dashed border-zinc-300 px-4 py-8 text-center text-xs text-zinc-500">
          No criterion yet. Without criteria, only each case&apos;s own checks are scored.
        </p>
      )}
    </div>
  );
};
