import type { NodeTypes } from "@xyflow/react";
import { AgentStepNode } from "./AgentStepNode";
import { EndNode } from "./EndNode";
import { StartNode } from "./StartNode";

/** Node renderers of the workflow canvas; defined once so React Flow never remounts them. */
export const workflowNodeTypes: NodeTypes = {
  start: StartNode,
  agent: AgentStepNode,
  end: EndNode,
};
