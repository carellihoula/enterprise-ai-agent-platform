"""Request and response schemas of the workflows API."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class NodePosition(BaseModel):
    """Position of a node on the canvas.

    Attributes:
        x (float): Horizontal position.
        y (float): Vertical position.
    """

    x: float
    y: float


class WorkflowNodeData(BaseModel):
    """Settings of a node; only agent nodes use them.

    Attributes:
        agent_id (str | None): Agent that runs the step.
        prompt (str): Instructions sent to the agent, with ``{{input}}``, ``{{previous}}``
            and ``{{step_N}}`` variables.
    """

    model_config = ConfigDict(extra="ignore")

    agent_id: str | None = Field(default=None, max_length=36)
    prompt: str = Field(default="", max_length=20000)


class WorkflowNode(BaseModel):
    """A node of the graph.

    Attributes:
        id (str): Node id, unique in the graph.
        type (str): ``start``, ``agent`` or ``end``.
        position (NodePosition): Canvas position.
        data (WorkflowNodeData): Node settings.
    """

    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1, max_length=64)
    type: Literal["start", "agent", "end"]
    position: NodePosition
    data: WorkflowNodeData = Field(default_factory=WorkflowNodeData)


class WorkflowEdge(BaseModel):
    """A link from one node to the next.

    Attributes:
        id (str): Edge id.
        source (str): Source node id.
        target (str): Target node id.
    """

    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1, max_length=140)
    source: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=64)


class WorkflowGraph(BaseModel):
    """The graph drawn in the editor.

    Attributes:
        nodes (list[WorkflowNode]): Nodes.
        edges (list[WorkflowEdge]): Links between nodes.
    """

    nodes: list[WorkflowNode] = Field(default_factory=list, max_length=60)
    edges: list[WorkflowEdge] = Field(default_factory=list, max_length=120)


class WorkflowCreate(BaseModel):
    """Request to create a workflow.

    Attributes:
        name (str): Workflow name.
        description (str | None): What it does.
        graph (WorkflowGraph | None): Initial graph; a Start linked to an End when omitted.
    """

    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    graph: WorkflowGraph | None = None


class WorkflowUpdate(BaseModel):
    """Request to change a workflow; omitted fields stay as they are.

    Attributes:
        name (str | None): New name.
        description (str | None): New description.
        graph (WorkflowGraph | None): New graph.
    """

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    graph: WorkflowGraph | None = None


class WorkflowRunCreate(BaseModel):
    """Request to run a workflow.

    Attributes:
        input (str): Text the first step starts from.
    """

    input: str = Field(min_length=1, max_length=50000)


class WorkflowRunBrief(BaseModel):
    """A run as listed in the history.

    Attributes:
        id (str): Run UUID.
        status (str): Run status.
        input (str): Start of the input, for display.
        error (str | None): Why it failed.
        created_at (datetime): Launch time.
        finished_at (datetime | None): End time.
    """

    id: str
    status: str
    input: str
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


class WorkflowRunDetail(WorkflowRunBrief):
    """A run with every step and the final answer.

    Attributes:
        workflow_id (str): Executed workflow.
        steps (list[dict[str, Any]]): Steps with their status, input and output.
        output (str | None): Answer of the last step.
    """

    workflow_id: str
    steps: list[dict[str, Any]]
    output: str | None = None


class WorkflowSummary(BaseModel):
    """A workflow as listed on the Workflows page.

    Attributes:
        id (str): Workflow UUID.
        name (str): Name.
        description (str | None): Description.
        step_count (int): Agent steps in the chain.
        runnable (bool): Whether the chain can run as drawn.
        last_run (WorkflowRunBrief | None): Latest run.
        updated_at (datetime): Last change.
    """

    id: str
    name: str
    description: str | None = None
    step_count: int
    runnable: bool
    last_run: WorkflowRunBrief | None = None
    updated_at: datetime


class WorkflowDetail(WorkflowSummary):
    """A workflow with its graph and what keeps it from running.

    Attributes:
        graph (WorkflowGraph): Graph as drawn.
        issues (list[str]): Problems to fix before a run.
    """

    graph: WorkflowGraph
    issues: list[str]
