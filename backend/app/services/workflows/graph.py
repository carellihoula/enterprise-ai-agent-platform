"""Reads a workflow graph as a set of agent steps and the links between them.

The editor saves the React Flow graph as drawn: nodes with positions and edges between them.
A node can feed several nodes (they then run in parallel) and several nodes can feed one (it
waits for all of them and receives all their answers). The graph is checked before a run: it
must lead from Start to Result without loops, and every step must be on such a path.
"""

import re
from collections import deque
from dataclasses import dataclass, field
from typing import Any

START = "start"
AGENT = "agent"
END = "end"

# [Templates] {{input}}, {{previous}} and {{step_N}}, with optional spaces inside the braces
_VARIABLE = re.compile(r"\{\{\s*(input|previous|step_(\d+))\s*\}\}")


@dataclass(frozen=True)
class ChainStep:
    """One agent step, in an order where every step comes after the steps it depends on.

    Attributes:
        node_id (str): Graph node id.
        agent_id (str | None): Agent that runs the step; None until one is chosen.
        prompt (str): Instructions sent to the agent, with variables.
        after (list[str]): Node ids whose answers this step receives; the Start id stands for
            the run input.
        wave (int): Length of the longest path from Start, from 1; steps of the same wave can
            run at the same time.
    """

    node_id: str
    agent_id: str | None
    prompt: str
    after: list[str] = field(default_factory=list)
    wave: int = 1


@dataclass(frozen=True)
class Chain:
    """The ordered steps of a graph and what keeps it from running.

    Attributes:
        steps (list[ChainStep]): Agent steps between Start and Result, dependencies first.
        result_from (list[str]): Node ids linked into Result; their answers form the result.
        start_id (str | None): Id of the Start node.
        issues (list[str]): Problems to fix before the workflow can run; empty when runnable.
    """

    steps: list[ChainStep]
    result_from: list[str]
    start_id: str | None
    issues: list[str]


def _nodes(graph: dict[str, Any]) -> list[dict[str, Any]]:
    """Returns the well-formed nodes of a graph.

    Args:
        graph (dict[str, Any]): Saved graph.

    Returns:
        list[dict[str, Any]]: Nodes that have an id.
    """
    raw = graph.get("nodes")
    if not isinstance(raw, list):
        return []
    return [node for node in raw if isinstance(node, dict) and isinstance(node.get("id"), str)]


def _links(graph: dict[str, Any], ids: set[str]) -> list[tuple[str, str]]:
    """Returns the distinct links between existing nodes, without self-links.

    Args:
        graph (dict[str, Any]): Saved graph.
        ids (set[str]): Ids of the existing nodes.

    Returns:
        list[tuple[str, str]]: Source and target of each link, in drawing order.
    """
    links: list[tuple[str, str]] = []
    raw = graph.get("edges")
    for edge in raw if isinstance(raw, list) else []:
        if not isinstance(edge, dict):
            continue
        source, target = edge.get("source"), edge.get("target")
        pair = (source, target)
        if source in ids and target in ids and source != target and pair not in links:
            links.append((str(source), str(target)))
    return links


def _reach(start: str, neighbours: dict[str, list[str]]) -> set[str]:
    """Lists the nodes reachable from one node.

    Args:
        start (str): First node.
        neighbours (dict[str, list[str]]): Next nodes of each node.

    Returns:
        set[str]: Reachable nodes, the first one included.
    """
    seen = {start}
    queue = deque([start])
    while queue:
        for nxt in neighbours.get(queue.popleft(), []):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def _settings(node: dict[str, Any]) -> tuple[str | None, str]:
    """Reads the agent and prompt of an agent node.

    Args:
        node (dict[str, Any]): Agent node.

    Returns:
        tuple[str | None, str]: Agent id (None when not chosen) and prompt.
    """
    raw = node.get("data")
    data: dict[str, Any] = raw if isinstance(raw, dict) else {}
    agent_id, prompt = data.get("agent_id"), data.get("prompt")
    return (
        agent_id if isinstance(agent_id, str) and agent_id else None,
        prompt if isinstance(prompt, str) else "",
    )


def _position(node: dict[str, Any]) -> tuple[float, float]:
    """Returns a node's canvas position, top to bottom then left to right.

    Args:
        node (dict[str, Any]): Node.

    Returns:
        tuple[float, float]: ``(y, x)``, used to number parallel steps as they are drawn.
    """
    raw = node.get("position")
    pos: dict[str, Any] = raw if isinstance(raw, dict) else {}
    x, y = pos.get("x"), pos.get("y")
    return (
        float(y) if isinstance(y, int | float) else 0.0,
        float(x) if isinstance(x, int | float) else 0.0,
    )


def read_chain(graph: dict[str, Any]) -> Chain:
    """Checks the graph and orders its steps so each one runs after the steps it depends on.

    Args:
        graph (dict[str, Any]): Saved graph.

    Returns:
        Chain: Ordered steps, the nodes feeding Result, and the issues that block a run.
    """
    nodes = _nodes(graph)
    by_id = {node["id"]: node for node in nodes}
    starts = [node["id"] for node in nodes if node.get("type") == START]
    ends = [node["id"] for node in nodes if node.get("type") == END]
    if len(starts) != 1 or len(ends) != 1:
        return Chain([], [], None, ["The workflow needs exactly one Start and one Result."])
    start, end = starts[0], ends[0]
    # [Direction] Nothing flows into Start or out of Result, whatever was drawn
    links = [(s, t) for s, t in _links(graph, set(by_id)) if t != start and s != end]
    forward: dict[str, list[str]] = {}
    backward: dict[str, list[str]] = {}
    for source, target in links:
        forward.setdefault(source, []).append(target)
        backward.setdefault(target, []).append(source)
    useful = _reach(start, forward) & _reach(end, backward)
    agents = [node["id"] for node in nodes if node.get("type") == AGENT]
    issues: list[str] = []
    if end not in useful:
        issues.append("Link the steps from Start to Result.")
    loose = [node_id for node_id in agents if node_id not in useful]
    if loose:
        issues.append(f"{len(loose)} step(s) are not on a path from Start to Result.")

    # [Order] Kahn's algorithm over the useful nodes; what is left over is in a loop
    incoming = {n: [s for s in backward.get(n, []) if s in useful] for n in useful}
    remaining = {n: len(incoming[n]) for n in useful}
    wave = dict.fromkeys(useful, 0)
    ready = sorted((n for n in useful if remaining[n] == 0), key=lambda n: _position(by_id[n]))
    ordered: list[str] = []
    while ready:
        current = ready.pop(0)
        ordered.append(current)
        for nxt in forward.get(current, []):
            if nxt not in useful:
                continue
            wave[nxt] = max(wave[nxt], wave[current] + 1)
            remaining[nxt] -= 1
            if remaining[nxt] == 0:
                ready.append(nxt)
                ready.sort(key=lambda n: _position(by_id[n]))
    if len(ordered) < len(useful):
        issues.append("Some links loop back to an earlier step. Remove the loop.")

    steps: list[ChainStep] = []
    for node_id in ordered:
        if by_id[node_id].get("type") != AGENT:
            continue
        agent_id, prompt = _settings(by_id[node_id])
        steps.append(ChainStep(node_id, agent_id, prompt, incoming[node_id], wave[node_id]))
    if not steps and not issues:
        issues.append("Add at least one agent step.")
    missing_agent = sum(1 for step in steps if step.agent_id is None)
    if missing_agent:
        issues.append(f"{missing_agent} step(s) have no agent chosen.")
    return Chain(steps, incoming.get(end, []), start, issues)


def combine(answers: list[tuple[str, str]]) -> str:
    """Merges the answers a node receives into one text.

    Args:
        answers (list[tuple[str, str]]): Label and text of each answer, in step order.

    Returns:
        str: The single answer as is, or each answer under its label when there are several.
    """
    if len(answers) == 1:
        return answers[0][1]
    return "\n\n".join(f"### {label}\n\n{text}" for label, text in answers)


def render_prompt(template: str, run_input: str, previous: str, outputs: list[str | None]) -> str:
    """Fills the variables of a step prompt.

    An empty prompt passes on the answers the step receives.

    Args:
        template (str): Step prompt with ``{{input}}``, ``{{previous}}`` and ``{{step_N}}``.
        run_input (str): Text the run started from.
        previous (str): Answers of the steps linked into this one, merged.
        outputs (list[str | None]): Output of each step by number (None when not run).

    Returns:
        str: The message sent to the step's agent.
    """
    if not template.strip():
        return previous

    def substitute(match: re.Match[str]) -> str:
        """Returns the value of one variable.

        Args:
            match (re.Match[str]): Matched variable.

        Returns:
            str: Its value; a step that has not answered is left as written.
        """
        name = match.group(1)
        if name == "input":
            return run_input
        if name == "previous":
            return previous
        index = int(match.group(2)) - 1
        value = outputs[index] if 0 <= index < len(outputs) else None
        return value if value is not None else match.group(0)

    return _VARIABLE.sub(substitute, template)
