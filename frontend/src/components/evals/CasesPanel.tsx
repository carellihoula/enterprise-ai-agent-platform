import React, { useState } from "react";
import { FileUp, Pencil, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import { useEvalDatasetMutations } from "@/hooks/useEvals";
import type { EvalCase, EvalCaseInput, EvalDatasetDetail } from "@/types/eval";
import { CaseDialog } from "./CaseDialog";
import { ImportCasesDialog } from "./ImportCasesDialog";

type Editor = { kind: "none" } | { kind: "case"; item: EvalCase | null } | { kind: "import" };

const SOURCE_LABELS: Record<string, string> = {
  import: "Imported",
  playground: "From Playground",
  trace: "From a trace",
};

/** Counts the checks a case adds to the dataset criteria. */
const checkCount = (item: EvalCase): number =>
  item.checks.must_contain.length +
  item.checks.must_not_contain.length +
  item.checks.expected_tools.length +
  item.checks.forbidden_tools.length +
  item.checks.expected_subagents.length +
  (item.checks.max_steps ? 1 : 0);

/**
 * Lists the cases of a dataset and opens their editor or the file import.
 */
export const CasesPanel: React.FC<{ dataset: EvalDatasetDetail }> = ({ dataset }) => {
  const { addCase, updateCase, removeCase, importCases } = useEvalDatasetMutations();
  const [editor, setEditor] = useState<Editor>({ kind: "none" });
  const confirm = useConfirmDialog();
  const close = () => {
    addCase.reset();
    updateCase.reset();
    importCases.reset();
    setEditor({ kind: "none" });
  };

  const save = (payload: EvalCaseInput) => {
    if (editor.kind !== "case") return;
    const done = { onSuccess: close };
    if (editor.item) {
      updateCase.mutate({ datasetId: dataset.id, caseId: editor.item.id, payload }, done);
    } else addCase.mutate({ datasetId: dataset.id, payload }, done);
  };
  const saveError = (editor.kind === "case" && (addCase.error || updateCase.error)) || null;

  return (
    <div className="space-y-3">
      {dataset.can_edit && (
        <div className="flex justify-end gap-2">
          <Button variant="outline" size="sm" className="text-xs gap-1.5" onClick={() => setEditor({ kind: "import" })}>
            <FileUp className="w-3.5 h-3.5" /> Import
          </Button>
          <Button size="sm" className="text-xs gap-1.5" onClick={() => setEditor({ kind: "case", item: null })}>
            <Plus className="w-3.5 h-3.5" /> Add case
          </Button>
        </div>
      )}
      {dataset.cases.length === 0 ? (
        <p className="rounded-xl border border-dashed border-zinc-300 px-4 py-8 text-center text-xs text-zinc-500">
          No case yet. Add questions by hand, import a file, or save answers from the Playground.
        </p>
      ) : (
        <ol className="divide-y divide-zinc-100 rounded-xl border border-zinc-200 bg-white">
          {dataset.cases.map((item, index) => (
            <li key={item.id} className="group flex items-start gap-3 px-4 py-3">
              <span className="mt-0.5 w-6 shrink-0 text-xs tabular-nums text-zinc-400">{index + 1}</span>
              <div className="min-w-0 flex-1">
                <p className="line-clamp-2 text-xs text-zinc-900">{item.input}</p>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-zinc-400">
                  {item.expected_output && <span>Expected answer</span>}
                  {checkCount(item) > 0 && <span>{checkCount(item)} check{checkCount(item) === 1 ? "" : "s"}</span>}
                  {item.source && SOURCE_LABELS[item.source] && <span>{SOURCE_LABELS[item.source]}</span>}
                  {item.tags.map((tag) => (
                    <span key={tag} className="rounded bg-zinc-100 px-1.5 py-px text-zinc-600">
                      {tag}
                    </span>
                  ))}
                </div>
              </div>
              {dataset.can_edit && (
                <div className="flex shrink-0 gap-1 sm:opacity-0 sm:group-hover:opacity-100">
                  <SimpleTooltip content="Edit case">
                    <Button variant="ghost" size="icon" className="h-7 w-7" aria-label="Edit case" onClick={() => setEditor({ kind: "case", item })}>
                      <Pencil className="w-3.5 h-3.5" />
                    </Button>
                  </SimpleTooltip>
                  <SimpleTooltip content="Delete case">
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-7 w-7 hover:text-rose-600"
                      aria-label="Delete case"
                      disabled={removeCase.isPending}
                      onClick={() =>
                        confirm.ask({
                          title: `Delete case ${index + 1}?`,
                          description: "Past runs keep their copy of it. This cannot be undone.",
                          onConfirm: () => removeCase.mutateAsync({ datasetId: dataset.id, caseId: item.id }),
                        })
                      }
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </Button>
                  </SimpleTooltip>
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
      {editor.kind === "case" && (
        <CaseDialog
          initial={editor.item}
          title={editor.item ? "Edit case" : "New case"}
          isSaving={addCase.isPending || updateCase.isPending}
          error={saveError ? saveError.message : null}
          onClose={close}
          onSave={save}
        />
      )}
      {editor.kind === "import" && (
        <ImportCasesDialog
          isImporting={importCases.isPending}
          error={importCases.error?.message ?? null}
          onClose={close}
          onImport={(cases) => importCases.mutate({ datasetId: dataset.id, cases }, { onSuccess: close })}
        />
      )}
      {confirm.dialog}
    </div>
  );
};
