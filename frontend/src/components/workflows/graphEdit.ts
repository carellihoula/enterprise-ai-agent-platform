/**
 * Editing helpers of a workflow graph: adding, removing and tidying steps.
 */

import type { Edge } from "@xyflow/react";
import type { FlowNode } from "./graph";

// [Layout] Distances between rows (waves) and between parallel steps of one row
const ROW_GAP = 180;
const COLUMN_GAP = 320;

const newStep = (position: { x: number; y: number }): FlowNode => ({
  id: `step-${crypto.randomUUID().slice(0, 8)}`,
  type: "agent",
  position,
  data: { agent_id: null, prompt: "" },
  deletable: true,
});

/**
 * Adds an agent step. After a selected node it is linked from that node and placed under it,
 * beside the node's other next steps; with nothing selected it is a free node to link by hand.
 */
export function addStep(
  nodes: FlowNode[],
  edges: Edge[],
  afterId: string | null,
): { nodes: FlowNode[]; edges: Edge[]; id: string } {
  const after = afterId ? nodes.find((node) => node.id === afterId) : undefined;
  if (!after) {
    const right = Math.max(0, ...nodes.map((node) => node.position.x));
    const middle = nodes.reduce((sum, node) => sum + node.position.y, 0) / Math.max(nodes.length, 1);
    const step = newStep({ x: right + COLUMN_GAP, y: Math.round(middle / 20) * 20 });
    return { nodes: [...nodes, step], edges, id: step.id };
  }
  const siblings = edges
    .filter((edge) => edge.source === after.id)
    .map((edge) => nodes.find((node) => node.id === edge.target && node.type === "agent"))
    .filter((node): node is FlowNode => Boolean(node));
  const x = siblings.length ? Math.max(...siblings.map((node) => node.position.x)) + COLUMN_GAP : after.position.x;
  const step = newStep({ x, y: after.position.y + ROW_GAP });
  return {
    nodes: [...nodes, step],
    edges: [...edges, { id: `${after.id}-${step.id}`, source: after.id, target: step.id }],
    id: step.id,
  };
}

/**
 * Removes a step and links each node that fed it to each node it fed, so the flow stays whole.
 */
export function removeStep(nodes: FlowNode[], edges: Edge[], stepId: string): { nodes: FlowNode[]; edges: Edge[] } {
  const sources = edges.filter((edge) => edge.target === stepId).map((edge) => edge.source);
  const targets = edges.filter((edge) => edge.source === stepId).map((edge) => edge.target);
  const kept = edges.filter((edge) => edge.source !== stepId && edge.target !== stepId);
  const bridges = sources.flatMap((source) =>
    targets
      .filter((target) => !kept.some((edge) => edge.source === source && edge.target === target))
      .map((target) => ({ id: `${source}-${target}`, source, target })),
  );
  return { nodes: nodes.filter((node) => node.id !== stepId), edges: [...kept, ...bridges] };
}

/**
 * Arranges the nodes in rows by their distance from Start, parallel steps side by side.
 */
export function tidyLayout(nodes: FlowNode[], edges: Edge[]): FlowNode[] {
  const start = nodes.find((node) => node.type === "start");
  const depth = new Map<string, number>();
  if (start) depth.set(start.id, 0);
  // [Longest Path] Relaxing every link n times places each node below all of its sources
  for (let pass = 0; pass < nodes.length; pass += 1) {
    let changed = false;
    for (const edge of edges) {
      const from = depth.get(edge.source);
      if (from !== undefined && (depth.get(edge.target) ?? -1) < from + 1 && from + 1 <= nodes.length) {
        depth.set(edge.target, from + 1);
        changed = true;
      }
    }
    if (!changed) break;
  }
  const end = nodes.find((node) => node.type === "end");
  const deepest = Math.max(0, ...[...depth].filter(([id]) => id !== end?.id).map(([, row]) => row));
  // [Result] Always on its own last row, even before it is linked
  if (end) depth.set(end.id, deepest + 1);
  const rows = new Map<number, FlowNode[]>();
  for (const node of nodes) {
    const row = depth.get(node.id) ?? deepest + 1;
    rows.set(row, [...(rows.get(row) ?? []), node]);
  }
  const placed = new Map<string, { x: number; y: number }>();
  for (const [row, members] of rows) {
    members.sort((a, b) => a.position.x - b.position.x);
    members.forEach((node, index) => {
      placed.set(node.id, { x: (index - (members.length - 1) / 2) * COLUMN_GAP, y: row * ROW_GAP });
    });
  }
  return nodes.map((node) => ({ ...node, position: placed.get(node.id) ?? node.position }));
}
