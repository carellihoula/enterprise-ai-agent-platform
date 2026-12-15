/**
 * Local editing state of a workflow graph, seeded once from the saved graph.
 */

import { useCallback, useMemo, useState } from "react";
import { addEdge, useEdgesState, useNodesState, type Connection, type Edge } from "@xyflow/react";
import type { WorkflowGraph } from "@/types/workflow";
import { toFlow, toGraph, type FlowNode, type StepNodeData } from "./graph";
import { addStep as addStepTo, removeStep, tidyLayout } from "./graphEdit";
import { createsCycle } from "./graphOrder";

/**
 * Holds the nodes and edges being edited and tells whether they differ from the saved graph.
 *
 * The caller mounts it once per workflow visit (keyed by id), so background refreshes of the
 * saved workflow never overwrite unsaved edits.
 */
export function useWorkflowGraph(saved: WorkflowGraph) {
  const initial = useMemo(() => toFlow(saved), [saved]);
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNode>(initial.nodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(initial.edges);
  const [baseline, setBaseline] = useState(() => JSON.stringify(toGraph(initial.nodes, initial.edges)));

  const graph = useMemo(() => toGraph(nodes, edges), [nodes, edges]);
  const dirty = JSON.stringify(graph) !== baseline;

  // [Free Linking] Any node can feed several nodes and be fed by several; only loops are refused
  const isValidConnection = useCallback(
    (connection: Connection | Edge) =>
      !!connection.source &&
      !!connection.target &&
      !edges.some((edge) => edge.source === connection.source && edge.target === connection.target) &&
      !createsCycle(edges, connection.source, connection.target),
    [edges],
  );

  const onConnect = useCallback(
    (connection: Connection) =>
      setEdges((current) => addEdge({ ...connection, id: `${connection.source}-${connection.target}` }, current)),
    [setEdges],
  );

  const addStep = useCallback(
    (afterId: string | null): string => {
      const result = addStepTo(nodes, edges, afterId);
      setNodes(result.nodes);
      setEdges(result.edges);
      return result.id;
    },
    [nodes, edges, setNodes, setEdges],
  );

  const deleteStep = useCallback(
    (stepId: string) => {
      const result = removeStep(nodes, edges, stepId);
      setNodes(result.nodes);
      setEdges(result.edges);
    },
    [nodes, edges, setNodes, setEdges],
  );

  const tidy = useCallback(() => setNodes(tidyLayout(nodes, edges)), [nodes, edges, setNodes]);

  const updateStep = useCallback(
    (stepId: string, patch: Partial<StepNodeData>) =>
      setNodes((current) =>
        current.map((node) => (node.id === stepId ? { ...node, data: { ...node.data, ...patch } } : node)),
      ),
    [setNodes],
  );

  const markSaved = useCallback((savedGraph: WorkflowGraph) => setBaseline(JSON.stringify(savedGraph)), []);

  return {
    nodes,
    edges,
    graph,
    dirty,
    onNodesChange,
    onEdgesChange,
    onConnect,
    isValidConnection,
    addStep,
    deleteStep,
    tidy,
    updateStep,
    markSaved,
  };
}
