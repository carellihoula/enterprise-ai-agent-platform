/**
 * View-level types of the evaluation screens.
 */

/** An agent that datasets can be created for. */
export interface EvalAgentOption {
  id: string;
  name: string;
}

/** Which evaluation screen is shown. */
export type EvalScreen =
  | { screen: "list" }
  | { screen: "dataset"; datasetId: string; tab?: DatasetTab }
  | { screen: "run"; runId: string }
  | { screen: "compare"; baseId: string; targetId: string }
  /** Three runs or more: the oldest is the reference for the others. */
  | { screen: "compareMany"; runIds: string[] };

export type DatasetTab = "cases" | "criteria" | "runs" | "settings";
