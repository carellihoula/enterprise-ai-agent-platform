import { useConfirmDialog } from "@/components/ui/confirm-dialog";
import { useEvalDatasetMutations } from "@/hooks/useEvals";
import type { EvalDataset } from "@/types/eval";

/**
 * Confirmed deletion of a whole evaluation: its cases, criteria, runs and results.
 *
 * Returns:
 *   askDelete: Opens the confirmation for a dataset; `onDeleted` runs once it is gone.
 *   dialog: The confirmation element to render.
 */
export function useDatasetDeletion() {
  const { remove } = useEvalDatasetMutations();
  const confirm = useConfirmDialog();
  const askDelete = (dataset: EvalDataset, onDeleted?: () => void) =>
    confirm.ask({
      title: `Delete ${dataset.name}?`,
      description: `Its ${dataset.case_count} case${dataset.case_count === 1 ? "" : "s"}, criteria, runs and results are deleted. The cost history in Usage is kept. This cannot be undone.`,
      confirmLabel: "Delete evaluation",
      onConfirm: async () => {
        await remove.mutateAsync(dataset.id);
        onDeleted?.();
      },
    });
  return { askDelete, dialog: confirm.dialog };
}
