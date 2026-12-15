"use client";

import React, { useMemo, useState } from "react";
import { Panel } from "@xyflow/react";
import { ConfirmDialog, type ConfirmRequest } from "@/components/ui/confirm-dialog";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useWorkflowMutations, useWorkflowRun, useWorkflowRuns } from "@/hooks/useWorkflows";
import type { WorkflowAgentOption, WorkflowDetail } from "@/types/workflow";
import { EditorHeader } from "./EditorHeader";
import { CanvasToolbar } from "./CanvasToolbar";
import { inputCounts, stepOrder } from "./graphOrder";
import { RunPanel } from "./RunPanel";
import { StepInspector } from "./StepInspector";
import { useWorkflowGraph } from "./useWorkflowGraph";
import { WorkflowCanvas } from "./WorkflowCanvas";

interface WorkflowEditorBodyProps {
  workflow: WorkflowDetail;
  agents: WorkflowAgentOption[];
  onBack: () => void;
  onOpenAgents?: () => void;
}

/**
 * Workflow editor: the graph on the canvas, the selected step's settings, and runs.
 */
export const WorkflowEditorBody: React.FC<WorkflowEditorBodyProps> = ({ workflow, agents, onBack, onOpenAgents }) => {
  const graph = useWorkflowGraph(workflow.graph);
  const { update, remove } = useWorkflowMutations();
  const [name, setName] = useState(workflow.name);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [panel, setPanel] = useState<"step" | "run">("run");
  const [runId, setRunId] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<ConfirmRequest | null>(null);

  const runs = useWorkflowRuns(workflow.id);
  const shownRunId = runId ?? runs.data?.[0]?.id ?? null;
  const run = useWorkflowRun(workflow.id, shownRunId);
  const dirty = graph.dirty || name.trim() !== workflow.name;

  const order = useMemo(() => stepOrder(graph.nodes, graph.edges), [graph.nodes, graph.edges]);
  const inputs = useMemo(() => inputCounts(graph.edges), [graph.edges]);
  const displayNodes = useMemo(() => {
    const agentById = new Map(agents.map((agent) => [agent.id, agent]));
    // [Canvas] The run's step statuses are drawn on the nodes while the Run panel is open
    const statusByNode =
      panel === "run" && run.data ? new Map(run.data.steps.map((step) => [step.node_id, step.status])) : null;
    return graph.nodes.map((node) => {
      if (node.type !== "agent") return node;
      const agent = node.data.agent_id ? agentById.get(node.data.agent_id) : undefined;
      return {
        ...node,
        data: {
          ...node.data,
          stepNumber: order.get(node.id)?.number,
          inputCount: inputs.get(node.id) ?? 0,
          agentName: agent?.name,
          agentAvatar: agent?.avatar,
          unpublished: agent ? !agent.published : false,
          runStatus: statusByNode?.get(node.id),
        },
      };
    });
  }, [graph.nodes, agents, order, inputs, panel, run.data]);
  const selectedNode = graph.nodes.find((node) => node.id === selectedId);
  const selected = selectedNode?.type === "agent" ? selectedNode : undefined;
  const agentNames = new Map(agents.map((agent) => [agent.id, agent.name]));
  // [Adding] New steps go after the selected node (Result has no next step)
  const anchor = selectedNode && selectedNode.type !== "end" ? selectedNode : null;
  const anchorLabel = !anchor
    ? null
    : anchor.type === "start"
      ? "Start"
      : order.get(anchor.id)
        ? `step ${order.get(anchor.id)?.number}`
        : (agentNames.get(anchor.data.agent_id ?? "") ?? "this step");

  const save = async (): Promise<boolean> => {
    setSaveError(null);
    if (!name.trim()) {
      setSaveError("Give the workflow a name.");
      return false;
    }
    try {
      const sent = graph.graph;
      await update.mutateAsync({ workflowId: workflow.id, payload: { name: name.trim(), graph: sent } });
      graph.markSaved(sent);
      return true;
    } catch (exc) {
      setSaveError(exc instanceof Error ? exc.message : "The workflow could not be saved.");
      return false;
    }
  };

  const selectNode = (nodeId: string | null) => {
    setSelectedId(nodeId);
    if (nodeId && graph.nodes.find((node) => node.id === nodeId)?.type === "agent") setPanel("step");
  };

  const addStep = () => {
    const id = graph.addStep(anchor?.id ?? null);
    setSelectedId(id);
    setPanel("step");
  };

  const back = () => {
    if (!dirty) return onBack();
    setConfirm({
      title: "Leave without saving?",
      description: "Your changes to this workflow will be lost.",
      confirmLabel: "Leave",
      onConfirm: onBack,
    });
  };

  const askDelete = () =>
    setConfirm({
      title: `Delete ${workflow.name}?`,
      description: "The workflow and its run history are deleted. The agents it uses are not affected.",
      confirmLabel: "Delete",
      onConfirm: async () => {
        await remove.mutateAsync(workflow.id);
        onBack();
      },
    });

  return (
    <div className="flex h-full flex-1 flex-col overflow-hidden bg-zinc-50">
      <EditorHeader
        name={name}
        onNameChange={setName}
        dirty={dirty}
        saving={update.isPending}
        error={saveError}
        onSave={save}
        onBack={back}
        onDelete={askDelete}
      />
      <div className="flex min-h-0 flex-1">
        <div className="relative min-w-0 flex-1">
          <WorkflowCanvas
            nodes={displayNodes}
            edges={graph.edges}
            onNodesChange={graph.onNodesChange}
            onEdgesChange={graph.onEdgesChange}
            onConnect={graph.onConnect}
            isValidConnection={graph.isValidConnection}
            onSelectNode={selectNode}
          >
            <Panel position="top-left">
              <CanvasToolbar afterLabel={anchorLabel} onAddStep={addStep} onTidy={graph.tidy} />
            </Panel>
          </WorkflowCanvas>
        </div>
        <aside className="flex w-[380px] shrink-0 flex-col border-l border-zinc-200 bg-white">
          <TabsList className="m-3 mb-0">
            <TabsTrigger active={panel === "step"} onClick={() => setPanel("step")}>
              Step
            </TabsTrigger>
            <TabsTrigger active={panel === "run"} onClick={() => setPanel("run")}>
              Run
            </TabsTrigger>
          </TabsList>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {panel === "run" ? (
              <RunPanel
                workflowId={workflow.id}
                issues={workflow.issues}
                dirty={dirty}
                runs={runs.data ?? []}
                run={run.data}
                onSelectRun={setRunId}
                onSave={save}
              />
            ) : selected ? (
              <StepInspector
                step={selected}
                stepNumber={order.get(selected.id)?.number}
                agents={agents}
                onChange={(patch) => graph.updateStep(selected.id, patch)}
                onRemove={() => {
                  graph.deleteStep(selected.id);
                  setSelectedId(null);
                }}
                onOpenAgents={onOpenAgents}
              />
            ) : (
              <p className="p-6 text-center text-xs text-zinc-500">
                Click a step on the canvas to choose its agent and instructions.
              </p>
            )}
          </div>
        </aside>
      </div>
      <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} />
    </div>
  );
};
