/**
 * Helpers to save part of a dataset's settings while keeping the rest unchanged.
 */

import type { EvalDataset, EvalDatasetSettings } from "@/types/eval";

/** The editable settings of a dataset, as stored on the server. */
export const settingsOf = (dataset: EvalDataset): EvalDatasetSettings => ({
  name: dataset.name,
  description: dataset.description,
  criteria: dataset.criteria,
  judge: dataset.judge,
  repetitions: dataset.repetitions,
  allow_side_effect_tools: dataset.allow_side_effect_tools,
});
