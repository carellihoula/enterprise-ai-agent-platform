import React from "react";
import { Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SimpleTooltip } from "@/components/ui/tooltip";
import type { EvalCriterion } from "@/types/eval";
import { criterionSpec } from "./criteriaCatalog";

interface CriterionRowProps {
  criterion: EvalCriterion;
  readOnly: boolean;
  onChange: (criterion: EvalCriterion) => void;
  onRemove: () => void;
}

/**
 * Edits one criterion: its label and, when its type takes one, its value.
 */
export const CriterionRow: React.FC<CriterionRowProps> = ({ criterion, readOnly, onChange, onRemove }) => {
  const spec = criterionSpec(criterion.type);
  return (
    <div className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-start">
      <div className="sm:w-56 shrink-0 space-y-1">
        <Input
          value={criterion.name}
          maxLength={120}
          disabled={readOnly}
          onChange={(e) => onChange({ ...criterion, name: e.target.value })}
          className="h-8 text-xs font-medium"
          aria-label="Criterion name"
        />
        <p className="text-xs text-zinc-400">{spec.description}</p>
      </div>
      <div className="flex-1">
        {spec.valueKind === "text" && (
          <Input
            value={String(criterion.value ?? "")}
            maxLength={4000}
            disabled={readOnly}
            placeholder={spec.placeholder}
            onChange={(e) => onChange({ ...criterion, value: e.target.value })}
            className="h-8 text-xs"
            aria-label="Criterion value"
          />
        )}
        {spec.valueKind === "number" && (
          <Input
            type="number"
            min={0}
            step="any"
            value={criterion.value === null || criterion.value === undefined ? "" : String(criterion.value)}
            disabled={readOnly}
            placeholder={spec.placeholder}
            onChange={(e) => onChange({ ...criterion, value: e.target.value === "" ? null : Number(e.target.value) })}
            className="h-8 w-32 text-xs"
            aria-label="Criterion value"
          />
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
