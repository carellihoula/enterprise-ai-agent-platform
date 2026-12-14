import React from "react";
import { Info, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SimpleTooltip } from "@/components/ui/tooltip";
import type { EvalCriterion } from "@/types/eval";
import { criterionSpec } from "./criteriaCatalog";

interface CriterionRowProps {
  criterion: EvalCriterion;
  readOnly: boolean;
  /** Cases with an expected answer, and all cases: explains where "Matches the expected answer" reads from. */
  expectedCount: { withAnswer: number; total: number };
  onChange: (criterion: EvalCriterion) => void;
  onRemove: () => void;
}

/** What a criterion without a value field relies on, so the empty space is never a puzzle. */
function noValueHint(type: EvalCriterion["type"], expected: CriterionRowProps["expectedCount"]): string {
  if (type === "judge_reference") {
    return `Nothing to type here: the judge reads each case's Expected answer, set in the Cases tab (open a case to edit it). ${expected.withAnswer} of ${expected.total} cases have one; the others skip this check.`;
  }
  if (type === "judge_groundedness") {
    return "Nothing to type here: the judge reads the knowledge base passages the agent retrieved. Cases where the agent searched nothing skip this check.";
  }
  return "Nothing to set: this check needs no value.";
}

/**
 * Edits one criterion: the name shown in results and, when its type takes one, its value.
 */
export const CriterionRow: React.FC<CriterionRowProps> = ({ criterion, readOnly, expectedCount, onChange, onRemove }) => {
  const spec = criterionSpec(criterion.type);
  const nameId = `criterion-name-${criterion.id}`;
  const valueId = `criterion-value-${criterion.id}`;
  return (
    <div className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-start">
      <div className="sm:w-56 shrink-0 space-y-1">
        <Label htmlFor={nameId} className="text-xs font-medium text-zinc-500">
          Name in results
        </Label>
        <Input
          id={nameId}
          value={criterion.name}
          maxLength={120}
          disabled={readOnly}
          onChange={(e) => onChange({ ...criterion, name: e.target.value })}
          className="h-8 text-xs font-medium"
        />
        <p className="text-xs text-zinc-400">{spec.label}</p>
      </div>
      <div className="min-w-0 flex-1 space-y-1">
        {spec.valueKind === "none" ? (
          <>
            <p className="text-xs text-zinc-600">{spec.description}</p>
            <p className="flex items-start gap-1.5 text-xs text-zinc-400">
              <Info className="mt-px w-3.5 h-3.5 shrink-0" />
              {noValueHint(criterion.type, expectedCount)}
            </p>
          </>
        ) : (
          <>
            <Label htmlFor={valueId} className="text-xs font-medium text-zinc-500">
              {spec.valueLabel ?? "Value"}
            </Label>
            {spec.valueKind === "text" ? (
              <Input
                id={valueId}
                value={String(criterion.value ?? "")}
                maxLength={4000}
                disabled={readOnly}
                placeholder={spec.placeholder}
                onChange={(e) => onChange({ ...criterion, value: e.target.value })}
                className="h-8 text-xs"
              />
            ) : (
              <Input
                id={valueId}
                type="number"
                min={0}
                step="any"
                value={criterion.value === null || criterion.value === undefined ? "" : String(criterion.value)}
                disabled={readOnly}
                placeholder={spec.placeholder}
                onChange={(e) => onChange({ ...criterion, value: e.target.value === "" ? null : Number(e.target.value) })}
                className="h-8 w-32 text-xs"
              />
            )}
            <p className="text-xs text-zinc-400">{spec.description}</p>
          </>
        )}
      </div>
      {!readOnly && (
        <SimpleTooltip content="Remove criterion">
          <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0 hover:text-rose-600" aria-label="Remove criterion" onClick={onRemove}>
            <Trash2 className="w-3.5 h-3.5" />
          </Button>
        </SimpleTooltip>
      )}
    </div>
  );
};
