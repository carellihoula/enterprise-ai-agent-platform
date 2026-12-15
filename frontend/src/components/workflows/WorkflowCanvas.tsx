"use client";

import React from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Connection,
  type Edge,
  type EdgeTypes,
  type OnConnect,
  type OnEdgesChange,
  type OnNodesChange,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "./workflowCanvas.css";
import type { FlowNode } from "./graph";
import { DeletableEdge } from "./DeletableEdge";
import { workflowNodeTypes } from "./nodes";

interface WorkflowCanvasProps {
  nodes: FlowNode[];
  edges: Edge[];
  onNodesChange: OnNodesChange<FlowNode>;
  onEdgesChange: OnEdgesChange<Edge>;
  onConnect: OnConnect;
  isValidConnection: (connection: Connection | Edge) => boolean;
  onSelectNode: (nodeId: string | null) => void;
  readOnly?: boolean;
  children?: React.ReactNode;
}

// [Edges] Rounded steps with an arrow show the direction the answers flow in
const EDGE_TYPES: EdgeTypes = { deletable: DeletableEdge };

const EDGE_OPTIONS = {
  type: "deletable",
  markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14, color: "#a1a1aa" },
  style: { stroke: "#a1a1aa", strokeWidth: 1.75 },
};

const MINIMAP_COLORS: Record<string, string> = { start: "#18181b", end: "#059669", agent: "#93c5fd" };

/**
 * The React Flow canvas of a workflow, on a dotted grid: nodes move and link freely, a node
 * can feed several nodes and be fed by several.
 */
export const WorkflowCanvas: React.FC<WorkflowCanvasProps> = ({
  nodes,
  edges,
  onNodesChange,
  onEdgesChange,
  onConnect,
  isValidConnection,
  onSelectNode,
  readOnly = false,
  children,
}) => (
  <ReactFlow
    className="workflow-canvas"
    nodes={nodes}
    edges={edges}
    nodeTypes={workflowNodeTypes}
    edgeTypes={EDGE_TYPES}
    onNodesChange={onNodesChange}
    onEdgesChange={onEdgesChange}
    onConnect={onConnect}
    isValidConnection={isValidConnection}
    onNodeClick={(_, node) => onSelectNode(node.id)}
    onPaneClick={() => onSelectNode(null)}
    defaultEdgeOptions={EDGE_OPTIONS}
    connectionLineStyle={{ stroke: "#18181b", strokeWidth: 1.75, strokeDasharray: "5 4" }}
    // [Deleting] Delete or Backspace removes the selected links and steps; Start and Result stay
    deleteKeyCode={["Delete", "Backspace"]}
    snapToGrid
    snapGrid={[20, 20]}
    nodesDraggable={!readOnly}
    nodesConnectable={!readOnly}
    fitView
    fitViewOptions={{ padding: 0.35, maxZoom: 1 }}
    minZoom={0.3}
    maxZoom={1.5}
    proOptions={{ hideAttribution: true }}
  >
    {/* [Grid] A dot every 20 px, matching the snap grid, so nodes line up on the dots */}
    <Background variant={BackgroundVariant.Dots} gap={20} size={1.25} color="#c4c4cc" />
    <Controls showInteractive={false} position="bottom-left" />
    <MiniMap
      position="bottom-right"
      pannable
      zoomable
      nodeBorderRadius={6}
      nodeColor={(node) => MINIMAP_COLORS[node.type ?? "agent"] ?? "#d4d4d8"}
      maskColor="rgba(250, 250, 250, 0.7)"
    />
    {children}
  </ReactFlow>
);
