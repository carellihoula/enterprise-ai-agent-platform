import React, { useState } from "react";
import { Loader2 } from "lucide-react";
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
import { Textarea } from "@/components/ui/textarea";
import type { EvalCase, EvalCaseChecks, EvalCaseInput } from "@/types/eval";
import { ListField } from "./ListField";

interface CaseDialogProps {
  /** Case being edited; null for a new one. */
  initial: Pick<EvalCase, "input" | "expected_output" | "checks" | "tags"> | null;
  title: string;
  isSaving: boolean;
  error: string | null;
  onClose: () => void;
  onSave: (payload: EvalCaseInput) => void;
}

const EMPTY_CHECKS: EvalCaseChecks = {
  must_contain: [],
  must_not_contain: [],
  expected_tools: [],
  forbidden_tools: [],
  expected_subagents: [],
  max_steps: null,
};

/**
 * Edits one case: the question, the expected answer and the checks specific to it.
 */
export const CaseDialog: React.FC<CaseDialogProps> = ({ initial, title, isSaving, error, onClose, onSave }) => {
  const [input, setInput] = useState(initial?.input ?? "");
  const [expected, setExpected] = useState(initial?.expected_output ?? "");
  const [checks, setChecks] = useState<EvalCaseChecks>({ ...EMPTY_CHECKS, ...initial?.checks });
  const [tags, setTags] = useState<string[]>(initial?.tags ?? []);
  const setCheck = <K extends keyof EvalCaseChecks>(key: K, value: EvalCaseChecks[K]) =>
    setChecks((prev) => ({ ...prev, [key]: value }));

  const submit = () =>
    onSave({ input: input.trim(), expected_output: expected.trim() || null, checks, tags });

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="text-sm">{title}</DialogTitle>
          <DialogDescription className="text-xs">
            Dataset criteria apply to every case; the checks below only to this one.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1">
            <Label className="text-xs font-medium text-zinc-700">Question</Label>
            <Textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              rows={4}
              maxLength={20000}
              placeholder="What the user asks the agent"
              className="text-xs"
            />
          </div>
          <div className="space-y-1">
            <Label className="text-xs font-medium text-zinc-700">Expected answer (optional)</Label>
            <Textarea
              value={expected}
              onChange={(e) => setExpected(e.target.value)}
              rows={3}
              maxLength={20000}
              placeholder="A reference answer, used by the 'Matches the expected answer' judge"
              className="text-xs"
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <ListField
              label="Must contain"
              values={checks.must_contain}
              onChange={(v) => setCheck("must_contain", v)}
              placeholder="e.g. 30 days, refund"
            />
            <ListField
              label="Must not contain"
              values={checks.must_not_contain}
              onChange={(v) => setCheck("must_not_contain", v)}
            />
            <ListField
              label="Expected tools"
              hint="Each must be called at least once."
              values={checks.expected_tools}
              onChange={(v) => setCheck("expected_tools", v)}
              placeholder="e.g. search_knowledge"
            />
            <ListField
              label="Forbidden tools"
              values={checks.forbidden_tools}
              onChange={(v) => setCheck("forbidden_tools", v)}
            />
            <ListField
              label="Expected sub-agents"
              hint="Each must receive a delegated task."
              values={checks.expected_subagents}
              onChange={(v) => setCheck("expected_subagents", v)}
            />
            <div className="space-y-1">
              <Label className="text-xs font-medium text-zinc-700">Maximum steps</Label>
              <Input
                type="number"
                min={1}
                max={100}
                value={checks.max_steps ?? ""}
                onChange={(e) => setCheck("max_steps", e.target.value ? Number(e.target.value) : null)}
                placeholder="No limit"
                className="h-8 text-xs"
              />
            </div>
          </div>
          <ListField label="Tags" values={tags} onChange={setTags} placeholder="e.g. billing, edge-case" />
          {error && <p className="text-xs text-rose-600">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" size="sm" className="text-xs" onClick={onClose}>
            Cancel
          </Button>
          <Button size="sm" className="text-xs gap-1.5" disabled={!input.trim() || isSaving} onClick={submit}>
            {isSaving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Save case
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
