import React, { useRef, useState } from "react";
import { FileUp, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { EvalCaseInput } from "@/types/eval";
import { parseCasesFile } from "./evalImport";

interface ImportCasesDialogProps {
  isImporting: boolean;
  error: string | null;
  onClose: () => void;
  onImport: (cases: EvalCaseInput[]) => void;
}

const MAX_CASES = 500;

/**
 * Reads a CSV or JSONL file, previews what it contains and appends its cases.
 */
export const ImportCasesDialog: React.FC<ImportCasesDialogProps> = ({ isImporting, error, onClose, onImport }) => {
  const fileRef = useRef<HTMLInputElement>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [cases, setCases] = useState<EvalCaseInput[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);

  const read = async (file: File) => {
    const result = parseCasesFile(file.name, await file.text());
    setFileName(file.name);
    setCases(result.cases.slice(0, MAX_CASES));
    setWarnings(
      result.cases.length > MAX_CASES
        ? [...result.errors, `Only the first ${MAX_CASES} cases are imported.`]
        : result.errors,
    );
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle className="text-sm">Import cases</DialogTitle>
          <DialogDescription className="text-xs">
            CSV with an <code>input</code> column, or JSON Lines with one case per line. Optional
            fields: <code>expected_output</code>, <code>tags</code>, <code>must_contain</code>,{" "}
            <code>must_not_contain</code>, <code>expected_tools</code>, <code>forbidden_tools</code>,{" "}
            <code>expected_subagents</code>, <code>max_steps</code>. In CSV, separate list items
            with <code>|</code>.
          </DialogDescription>
        </DialogHeader>
        <input
          ref={fileRef}
          type="file"
          accept=".csv,.jsonl,.ndjson,.json"
          className="hidden"
          onChange={(e) => e.target.files?.[0] && void read(e.target.files[0])}
        />
        <button
          type="button"
          onClick={() => fileRef.current?.click()}
          className="flex w-full flex-col items-center gap-2 rounded-xl border border-dashed border-zinc-300 bg-zinc-50/60 px-4 py-6 text-xs text-zinc-600 hover:bg-zinc-50 cursor-pointer"
        >
          <FileUp className="w-5 h-5 text-zinc-400" />
          {fileName ? `${fileName}: ${cases.length} case${cases.length === 1 ? "" : "s"} found` : "Choose a file"}
        </button>
        {cases.length > 0 && (
          <ul className="max-h-40 overflow-y-auto rounded-lg border border-zinc-200 text-xs divide-y divide-zinc-100">
            {cases.slice(0, 20).map((item, index) => (
              <li key={index} className="truncate px-3 py-1.5 text-zinc-700">
                {item.input}
              </li>
            ))}
          </ul>
        )}
        {warnings.length > 0 && (
          <ul className="space-y-0.5 text-xs text-amber-700">
            {warnings.slice(0, 5).map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        )}
        {error && <p className="text-xs text-rose-600">{error}</p>}
        <DialogFooter>
          <Button variant="outline" size="sm" className="text-xs" onClick={onClose}>
            Cancel
          </Button>
          <Button
            size="sm"
            className="text-xs gap-1.5"
            disabled={cases.length === 0 || isImporting}
            onClick={() => onImport(cases)}
          >
            {isImporting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Import {cases.length || ""} case{cases.length === 1 ? "" : "s"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
