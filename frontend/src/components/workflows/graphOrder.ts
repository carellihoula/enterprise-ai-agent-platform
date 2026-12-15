/**
 * Ordering of a workflow graph, mirroring the server: steps are numbered so that each one
 * comes after the steps it depends on, and links that would close a loop are refused.
 */

import type { Edge } from "@xyflow/react";
import type { FlowNode } from "./graph";

const byPosition = (nodes: Map<string, FlowNode>) => (a: string, b: string) => {
  const pa = nodes.get(a)?.position ?? { x: 0, y: 0 };
  const pb = nodes.get(b)?.position ?? { x: 0, y: 0 };
  return pa.y - pb.y || pa.x - pb.x;
};

/**
 * Lists the nodes reachable from one node by following links forwards or backwards.
 */
function reach(from: string, edges: Edge[], forwards: boolean): Set<string> {
  const seen = new Set([from]);
  const queue = [from];
  while (queue.length) {
    const current = queue.shift() as string;
    for (const edge of edges) {
      const [here, there] = forwards ? [edge.source, edge.target] : [edge.target, edge.source];
      if (here === current && !seen.has(there)) {
        seen.add(there);
        queue.push(there);
      }
    }
  }
  return seen;
}

/**
 * Numbers the agent steps on a path from Start to Result, dependencies first.
 *
 * Returns: the step number and wave (longest distance from Start) of each numbered node.
 */
export function stepOrder(nodes: FlowNode[], edges: Edge[]): Map<string, { number: number; wave: number }> {
  const start = nodes.find((node) => node.type === "start");
  const end = nodes.find((node) => node.type === "end");
  const order = new Map<string, { number: number; wave: number }>();
  if (!start || !end) return order;
  const useful = reach(start.id, edges, true);
  const leadsToEnd = reach(end.id, edges, false);
  for (const id of [...useful]) if (!leadsToEnd.has(id)) useful.delete(id);
  const links = edges.filter((edge) => useful.has(edge.source) && useful.has(edge.target));
  const remaining = new Map([...useful].map((id) => [id, links.filter((edge) => edge.target === id).length]));
  const wave = new Map([...useful].map((id) => [id, 0]));
  const sort = byPosition(new Map(nodes.map((node) => [node.id, node])));
  const ready = [...useful].filter((id) => remaining.get(id) === 0).sort(sort);
  const types = new Map(nodes.map((node) => [node.id, node.type]));
  while (ready.length) {
    const current = ready.shift() as string;
    if (types.get(current) === "agent") {
      order.set(current, { number: order.size + 1, wave: wave.get(current) ?? 0 });
    }
    for (const edge of links.filter((link) => link.source === current)) {
      wave.set(edge.target, Math.max(wave.get(edge.target) ?? 0, (wave.get(current) ?? 0) + 1));
      remaining.set(edge.target, (remaining.get(edge.target) ?? 1) - 1);
      if (remaining.get(edge.target) === 0) {
        ready.push(edge.target);
        ready.sort(sort);
      }
    }
  }
  return order;
}

/**
 * Tells whether a new link from `source` to `target` would make the graph loop.
 */
export function createsCycle(edges: Edge[], source: string, target: string): boolean {
  return source === target || reach(target, edges, true).has(source);
}

/**
 * Counts the links coming into each node.
 */
export function inputCounts(edges: Edge[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const edge of edges) counts.set(edge.target, (counts.get(edge.target) ?? 0) + 1);
  return counts;
}
