import React, { useState } from "react";
import { Check, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { useEvalDatasetMutations, useEvalDatasets } from "@/hooks/useEvals";

interface AddToDatasetDialogProps {
  agentId: string;
  question: string;
  answer: string;
  onClose: () => void;
}

/**
 * Saves a Playground exchange as a case of one of the agent's datasets.
 */
export const AddToDatasetDialog: React.FC<AddToDatasetDialogProps> = ({ agentId, question, answer, onClose }) => {
  const datasets = useEvalDatasets(agentId);
  const { addCase } = useEvalDatasetMutations();
  const editable = (datasets.data ?? []).filter((dataset) => dataset.can_edit);
  const [datasetId, setDatasetId] = useState("");
  const [input, setInput] = useState(question);
  const [useAnswer, setUseAnswer] = useState(true);
  const [expected, setExpected] = useState(answer);
  const chosen = datasetId || editable[0]?.id || "";

  const save = () =>
    addCase.mutate(
      {
        datasetId: chosen,
        payload: { input: input.trim(), expected_output: useAnswer ? expected.trim() || null : null, source: "playground" },
      },
      { onSuccess: () => setTimeout(onClose, 600) },
    );

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle className="text-sm">Add to a dataset</DialogTitle>
          <DialogDescription className="text-xs">
            Keep this question as a test case, with the answer as the reference when it is right.
          </DialogDescription>
        </DialogHeader>
        {datasets.isLoading ? (
          <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />
        ) : editable.length === 0 ? (
          <p className="text-xs text-zinc-500">
            This agent has no dataset you can edit. Create one in Evaluations first.
          </p>
        ) : (
          <div className="space-y-3">
            <div className="space-y-1">
              <Label className="text-xs font-medium text-zinc-700">Dataset</Label>
              <Select value={chosen} onValueChange={setDatasetId}>
                <SelectTrigger className="h-8">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {editable.map((dataset) => (
                    <SelectItem key={dataset.id} value={dataset.id} className="text-xs">
                      {dataset.name} ({dataset.case_count})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label className="text-xs font-medium text-zinc-700">Question</Label>
              <Textarea value={input} rows={3} maxLength={20000} onChange={(e) => setInput(e.target.value)} className="text-xs" />
            </div>
            <div className="flex items-center justify-between gap-3">
              <Label className="text-xs font-medium text-zinc-700">Use the answer as the expected answer</Label>
              <Switch checked={useAnswer} onCheckedChange={setUseAnswer} aria-label="Use the answer as the expected answer" />
            </div>
            {useAnswer && (
              <Textarea value={expected} rows={5} maxLength={20000} onChange={(e) => setExpected(e.target.value)} className="text-xs" />
            )}
            {addCase.error && <p className="text-xs text-rose-600">{addCase.error.message}</p>}
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" size="sm" className="text-xs" onClick={onClose}>
            Cancel
          </Button>
          <Button
            size="sm"
            className="text-xs gap-1.5"
            disabled={!chosen || !input.trim() || addCase.isPending || addCase.isSuccess}
            onClick={save}
          >
            {addCase.isPending && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            {addCase.isSuccess && <Check className="w-3.5 h-3.5" />}
            {addCase.isSuccess ? "Added" : "Add case"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
