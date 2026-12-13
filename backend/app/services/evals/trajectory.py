"""Metrics of the path an agent took to answer: steps, tools, delegations and failures.

Computed from the trace steps of an attempt (the Playground format), so they describe exactly
what the reader sees in the trajectory.
"""

from dataclasses import asdict, dataclass, field
from typing import Any

from app.engine.task_list import TASK_LIST_TOOL
from app.services.subagents import DELEGATE_TOOL

# [Blocked Calls] Tool outputs of calls a policy or the evaluation sandbox refused
_BLOCKED_MARKERS = ("Blocked by governance policy", "Blocked during evaluation")
# [Bookkeeping] The task list records a plan; it is not a step towards the answer
_NOT_STEPS = frozenset({TASK_LIST_TOOL})


@dataclass
class TrajectoryMetrics:
    """What the agent did on its way to the answer.

    Attributes:
        steps (int): Tool calls and delegations of the agent itself.
        nested_steps (int): Tool calls made by its sub-agents.
        failed_tools (int): Calls that failed (errors, not refusals).
        blocked_tools (int): Calls refused by a policy or the evaluation sandbox.
        delegations (list[str]): Sub-agents delegated to, in order.
        tools (list[str]): Every tool called, nested calls included, in order.
        limit_reached (bool): Whether the run hit its step or token limit.
    """

    steps: int = 0
    nested_steps: int = 0
    failed_tools: int = 0
    blocked_tools: int = 0
    delegations: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    limit_reached: bool = False

    def as_dict(self) -> dict[str, Any]:
        """Serializes the metrics for storage.

        Returns:
            dict[str, Any]: Plain values.
        """
        return asdict(self)


def _is_blocked(step: dict[str, Any]) -> bool:
    """Tells whether a tool step was refused rather than failed.

    Args:
        step (dict[str, Any]): Tool step.

    Returns:
        bool: True when its output is a refusal.
    """
    output = str(step.get("output") or "")
    return any(marker in output for marker in _BLOCKED_MARKERS)


def _walk(steps: list[dict[str, Any]], metrics: TrajectoryMetrics, nested: bool) -> None:
    """Adds the tool steps of one level, then of its sub-agents, to the metrics.

    Args:
        steps (list[dict[str, Any]]): Steps of one level.
        metrics (TrajectoryMetrics): Metrics being filled.
        nested (bool): Whether these steps belong to a sub-agent.
    """
    for step in steps:
        if step.get("type") != "tool":
            continue
        name = str(step.get("name") or "")
        # [Expected Tools] Bookkeeping tools still count as called, only not as steps
        metrics.tools.append(name)
        if name in _NOT_STEPS:
            continue
        if nested:
            metrics.nested_steps += 1
        else:
            metrics.steps += 1
        if step.get("status") == "error":
            if _is_blocked(step):
                metrics.blocked_tools += 1
            else:
                metrics.failed_tools += 1
        if name == DELEGATE_TOOL:
            arguments = step.get("arguments") or {}
            metrics.delegations.append(str(arguments.get("subagent") or ""))
        children = step.get("children")
        if isinstance(children, list):
            _walk(children, metrics, nested=True)


def trajectory_metrics(steps: list[dict[str, Any]], limit_reached: bool) -> TrajectoryMetrics:
    """Computes the path metrics of an attempt.

    Args:
        steps (list[dict[str, Any]]): Trace steps of the attempt.
        limit_reached (bool): Whether the loop announced a run limit.

    Returns:
        TrajectoryMetrics: Metrics.
    """
    metrics = TrajectoryMetrics(limit_reached=limit_reached)
    _walk(steps, metrics, nested=False)
    return metrics


def tool_matches(called: str, expected: str) -> bool:
    """Tells whether a called tool is the expected one, by full or short name.

    MCP tools are named ``server__tool``; a case may name either form.

    Args:
        called (str): Name of the called tool.
        expected (str): Name written in the case.

    Returns:
        bool: True when they designate the same tool.
    """
    called_l = called.lower()
    expected_l = expected.strip().lower()
    return called_l == expected_l or called_l.endswith(f"__{expected_l}")
