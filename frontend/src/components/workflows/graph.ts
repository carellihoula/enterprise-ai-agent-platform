/**
 * Conversions between the saved workflow graph and React Flow nodes, and the node data type.
 *
 * Ordering lives in `graphOrder.ts` and editing helpers in `graphEdit.ts`.
 */

import type { Edge, Node } from "@xyflow/react";
import type {
  WorkflowGraph,
  WorkflowNodeType,
  WorkflowStepStatus,
} from "@/types/workflow";

/** Data of a canvas node: saved settings plus display fields computed by the editor. */
export type StepNodeData = {
  agent_id?: string | null;
  prompt?: string;
  stepNumber?: number;
  agentName?: string;
  agentAvatar?: string | null;
  unpublished?: boolean;
  runStatus?: WorkflowStepStatus;
  /** Number of nodes linked into this step; above 1 it merges their answers. */
  inputCount?: number;
};

export type FlowNode = Node<StepNodeData, WorkflowNodeType>;


/**
 * Turns the saved graph into React Flow nodes and edges.
 */
export function toFlow(graph: WorkflowGraph): { nodes: FlowNode[]; edges: Edge[] } {
  return {
    nodes: graph.nodes.map((node) => ({
      id: node.id,
      type: node.type,
      position: node.position,
      data: { agent_id: node.data.agent_id ?? null, prompt: node.data.prompt ?? "" },
      deletable: node.type === "agent",
    })),
    edges: graph.edges.map((edge) => ({ id: edge.id, source: edge.source, target: edge.target })),
  };
}

/**
 * Keeps only what the server stores: no selection, sizes or display fields.
 */
export function toGraph(nodes: FlowNode[], edges: Edge[]): WorkflowGraph {
  return {
    nodes: nodes.map((node) => ({
      id: node.id,
      type: node.type ?? "agent",
      position: { x: Math.round(node.position.x), y: Math.round(node.position.y) },
      data:
        node.type === "agent"
          ? { agent_id: node.data.agent_id ?? null, prompt: node.data.prompt ?? "" }
          : {},
    })),
    edges: edges.map((edge) => ({ id: edge.id, source: edge.source, target: edge.target })),
  };
}

/** Variables a step prompt can use, with what they hold. */
export const PROMPT_VARIABLES: { token: string; label: string }[] = [
  { token: "{{input}}", label: "Run input" },
  { token: "{{previous}}", label: "Answers of the steps linked into this one" },
];
