"""Rule-based scoring of an attempt: checks on the answer and on the trajectory.

These checks are free and deterministic, so they run first; the LLM judge only covers what
rules cannot verify. Each check gives a score entry with the reason shown to the reader.
"""

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from app.models.eval_schemas import (
    OUTPUT_TYPES,
    TRAJECTORY_TYPES,
    EvalCaseChecks,
    EvalCriterion,
)
from app.services.evals.trajectory import TrajectoryMetrics, tool_matches

ScoreKind = Literal["output", "trajectory", "judge"]

_URL_RE = re.compile(r"https?://[^\s)>\]\"']+")
# [Catastrophic Patterns] User regexes run on model output; a bounded input keeps them fast
_MAX_REGEX_INPUT = 50_000


@dataclass
class Score:
    """Result of one criterion on one attempt.

    Attributes:
        criterion_id (str): Criterion identifier (``case:<check>`` for case checks).
        name (str): Label.
        kind (ScoreKind): output, trajectory or judge.
        passed (bool): Whether the attempt meets it.
        reason (str): Why, in one sentence.
    """

    criterion_id: str
    name: str
    kind: ScoreKind
    passed: bool
    reason: str

    def as_dict(self) -> dict[str, Any]:
        """Serializes the score for storage.

        Returns:
            dict[str, Any]: Plain values.
        """
        return asdict(self)


@dataclass
class Attempt:
    """What one attempt produced, as the checks read it.

    Attributes:
        output (str): Final answer.
        metrics (TrajectoryMetrics): Path metrics.
        cost_usd (float | None): Cost of the agent's model calls; None when unpriced.
        latency_ms (int): Wall-clock duration.
        retrieved (list[str]): Knowledge base passages the agent read.
    """

    output: str
    metrics: TrajectoryMetrics
    cost_usd: float | None = None
    latency_ms: int = 0
    retrieved: list[str] = field(default_factory=list)


def _contains(text: str, needle: str) -> bool:
    """Case-insensitive substring test.

    Args:
        text (str): Answer.
        needle (str): Expected text.

    Returns:
        bool: True when found.
    """
    return needle.lower() in text.lower()


def _output_score(criterion: EvalCriterion, attempt: Attempt) -> Score:
    """Scores a criterion on the answer.

    Args:
        criterion (EvalCriterion): Output criterion.
        attempt (Attempt): Attempt.

    Returns:
        Score: Result.
    """
    text = attempt.output
    value = criterion.value

    def score(passed: bool, reason: str) -> Score:
        return Score(criterion.id, criterion.name, "output", passed, reason)

    if criterion.type == "contains":
        found = _contains(text, str(value))
        return score(found, f"The answer {'includes' if found else 'does not include'} '{value}'.")
    if criterion.type == "not_contains":
        found = _contains(text, str(value))
        return score(
            not found, f"The answer {'includes' if found else 'does not include'} '{value}'."
        )
    if criterion.type == "regex":
        matched = re.search(str(value), text[:_MAX_REGEX_INPUT]) is not None
        return score(
            matched, "The answer matches the pattern." if matched else "No match for the pattern."
        )
    if criterion.type == "json_valid":
        try:
            json.loads(_strip_fences(text))
            return score(True, "The answer is valid JSON.")
        except ValueError as exc:
            return score(False, f"The answer is not valid JSON: {exc}.")
    if criterion.type == "min_urls":
        count = len(set(_URL_RE.findall(text)))
        needed = int(float(value or 0))
        return score(count >= needed, f"{count} distinct URL(s) cited, {needed} required.")
    # [max_length] The only output criterion left
    limit = int(float(value or 0))
    return score(len(text) <= limit, f"{len(text)} characters, at most {limit} allowed.")


def _strip_fences(text: str) -> str:
    """Removes a Markdown code fence around a JSON answer.

    Args:
        text (str): Answer.

    Returns:
        str: Content of the fence, or the answer unchanged.
    """
    stripped = text.strip()
    fenced = re.match(r"^```[a-zA-Z]*\s*(.*?)\s*```$", stripped, re.DOTALL)
    return fenced.group(1) if fenced else stripped


def _trajectory_score(criterion: EvalCriterion, attempt: Attempt) -> Score | None:
    """Scores a criterion on the path the agent took.

    Args:
        criterion (EvalCriterion): Trajectory criterion.
        attempt (Attempt): Attempt.

    Returns:
        Score | None: Result, or None when it cannot be measured (no price for the model).
    """
    metrics = attempt.metrics
    value = float(criterion.value or 0)

    def score(passed: bool, reason: str) -> Score:
        return Score(criterion.id, criterion.name, "trajectory", passed, reason)

    if criterion.type == "max_steps":
        return score(
            metrics.steps <= value, f"{metrics.steps} step(s), at most {int(value)} allowed."
        )
    if criterion.type == "no_failed_tools":
        failed = metrics.failed_tools
        return score(
            failed == 0, "No tool call failed." if not failed else f"{failed} tool call(s) failed."
        )
    if criterion.type == "max_cost_usd":
        if attempt.cost_usd is None:
            return None
        return score(
            attempt.cost_usd <= value,
            f"Cost ${attempt.cost_usd:.4f}, at most ${value:.4f} allowed.",
        )
    seconds = attempt.latency_ms / 1000
    return score(seconds <= value, f"{seconds:.1f} s, at most {value:g} s allowed.")


def criterion_scores(criteria: list[EvalCriterion], attempt: Attempt) -> list[Score]:
    """Scores the rule-based criteria of a dataset.

    Args:
        criteria (list[EvalCriterion]): Dataset criteria; judge criteria are skipped.
        attempt (Attempt): Attempt.

    Returns:
        list[Score]: Results of the applicable criteria.
    """
    scores: list[Score] = []
    for criterion in criteria:
        if criterion.type in OUTPUT_TYPES:
            scores.append(_output_score(criterion, attempt))
        elif criterion.type in TRAJECTORY_TYPES:
            result = _trajectory_score(criterion, attempt)
            if result is not None:
                scores.append(result)
    return scores


def case_check_scores(checks: EvalCaseChecks, attempt: Attempt) -> list[Score]:
    """Scores the expectations written on one case.

    Args:
        checks (EvalCaseChecks): Case expectations.
        attempt (Attempt): Attempt.

    Returns:
        list[Score]: One result per expectation that is set.
    """
    scores: list[Score] = []
    text = attempt.output
    metrics = attempt.metrics
    if checks.must_contain:
        missing = [item for item in checks.must_contain if not _contains(text, item)]
        scores.append(
            Score(
                "case:must_contain",
                "Includes expected text",
                "output",
                not missing,
                f"Missing: {', '.join(missing)}." if missing else "Every expected text is there.",
            )
        )
    if checks.must_not_contain:
        present = [item for item in checks.must_not_contain if _contains(text, item)]
        scores.append(
            Score(
                "case:must_not_contain",
                "Avoids forbidden text",
                "output",
                not present,
                f"Found: {', '.join(present)}." if present else "No forbidden text.",
            )
        )
    if checks.expected_tools:
        missing = [
            tool
            for tool in checks.expected_tools
            if not any(tool_matches(called, tool) for called in metrics.tools)
        ]
        scores.append(
            Score(
                "case:expected_tools",
                "Calls the expected tools",
                "trajectory",
                not missing,
                f"Not called: {', '.join(missing)}."
                if missing
                else "Every expected tool was called.",
            )
        )
    if checks.forbidden_tools:
        called = [
            tool
            for tool in checks.forbidden_tools
            if any(tool_matches(name, tool) for name in metrics.tools)
        ]
        scores.append(
            Score(
                "case:forbidden_tools",
                "Avoids forbidden tools",
                "trajectory",
                not called,
                f"Called: {', '.join(called)}." if called else "No forbidden tool was called.",
            )
        )
    if checks.expected_subagents:
        delegated = {name.lower() for name in metrics.delegations}
        missing = [name for name in checks.expected_subagents if name.lower() not in delegated]
        scores.append(
            Score(
                "case:expected_subagents",
                "Delegates to the expected sub-agents",
                "trajectory",
                not missing,
                f"Not delegated to: {', '.join(missing)}."
                if missing
                else "Delegated to every expected sub-agent.",
            )
        )
    if checks.max_steps is not None:
        scores.append(
            Score(
                "case:max_steps",
                "Stays within the step budget",
                "trajectory",
                metrics.steps <= checks.max_steps,
                f"{metrics.steps} step(s), at most {checks.max_steps} allowed.",
            )
        )
    return scores


def overall(scores: list[Score]) -> tuple[bool, float]:
    """Combines the scores of an attempt.

    Args:
        scores (list[Score]): Every score of the attempt.

    Returns:
        tuple[bool, float]: Whether every criterion passed, and the share passed (1.0 when
        nothing applied: an answer with no criterion is not a failure).
    """
    if not scores:
        return True, 1.0
    passed = sum(1 for score in scores if score.passed)
    return passed == len(scores), passed / len(scores)
