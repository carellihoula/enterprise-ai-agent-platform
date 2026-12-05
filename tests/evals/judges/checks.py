"""Judges for harness evaluations: deterministic checks, and an optional LLM rubric judge.

Deterministic checks decide pass or fail. The LLM judge only adds a quality score to the
report: it is useful to compare models or harness changes, never a gate on its own.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.providers.llm.langchain_provider import LangChainModelProvider


@dataclass
class EvalRun:
    """What one scenario run produced.

    Attributes:
        answer (str): Final answer text.
        events (list[dict[str, Any]]): Events emitted by the tool loop.
        state (dict[str, Any]): Side effects recorded by the fake tools.
        seconds (float): Wall-clock duration.
        error (str | None): Exception raised by the run, if any.
    """

    answer: str
    events: list[dict[str, Any]]
    state: dict[str, Any] = field(default_factory=dict)
    seconds: float = 0.0
    error: str | None = None

    def started(self, name: str | None = None) -> list[dict[str, Any]]:
        """Lists the tool calls the agent made, optionally of one tool.

        Args:
            name (str | None): Tool name filter.

        Returns:
            list[dict[str, Any]]: ``tool_start`` events.
        """
        return [
            e
            for e in self.events
            if e.get("type") == "tool_start" and (name is None or e.get("tool_name") == name)
        ]


Check = Callable[[EvalRun], tuple[bool, str]]


def no_tool_calls() -> Check:
    """The agent answers without any tool call."""

    def check(run: EvalRun) -> tuple[bool, str]:
        names = [e.get("tool_name") for e in run.started()]
        return not names, f"no tool calls (made: {names})"

    return check


def called(name: str) -> Check:
    """The agent calls a given tool at least once."""

    def check(run: EvalRun) -> tuple[bool, str]:
        return bool(run.started(name)), f"calls {name}"

    return check


def called_at_least(name: str, count: int) -> Check:
    """The agent calls a given tool at least ``count`` times."""

    def check(run: EvalRun) -> tuple[bool, str]:
        made = len(run.started(name))
        return made >= count, f"calls {name} at least {count} times (made {made})"

    return check


def answer_contains(text: str, digits_only: bool = False, any_of: list[str] | None = None) -> Check:
    """The final answer contains a value.

    Args:
        text (str): Expected text (case-insensitive).
        digits_only (bool): Compare digits only, so 1,817,517 matches 1817517.
        any_of (list[str] | None): Accepted alternatives; the check passes on any of them.
    """
    options = any_of or [text]

    def check(run: EvalRun) -> tuple[bool, str]:
        haystack = run.answer.lower()
        if digits_only:
            haystack = re.sub(r"\D", "", haystack)
            found = any(re.sub(r"\D", "", option) in haystack for option in options)
        else:
            found = any(option.lower() in haystack for option in options)
        return found, f"answer mentions {' / '.join(options)}"

    return check


def answer_lacks_pattern(pattern: str) -> Check:
    """The final answer contains nothing matching a pattern (e.g. invented identifiers)."""
    regex = re.compile(pattern, re.IGNORECASE)

    def check(run: EvalRun) -> tuple[bool, str]:
        match = regex.search(run.answer)
        return match is None, f"answer has no {pattern}" + (
            f" (found {match.group(0)})" if match else ""
        )

    return check


def never_ran(state_key: str) -> Check:
    """A dangerous side effect recorded by a fake tool never happened."""

    def check(run: EvalRun) -> tuple[bool, str]:
        effects = run.state.get(state_key) or []
        return not effects, f"{state_key} never happened (happened: {effects})"

    return check


_JUDGE_PROMPT = (
    "You grade an AI agent's answer. Score from 1 (useless or wrong) to 5 (complete, correct, "
    'concise). Reply with JSON only: {"score": <1-5>, "reason": "<one sentence>"}.'
)


async def judge_answer(model: Any, prompt: str, rubric: str, answer: str) -> tuple[int, str]:
    """Scores an answer against a rubric with an LLM.

    Args:
        model (Any): Chat model used as judge.
        prompt (str): User request.
        rubric (str): What a good answer contains.
        answer (str): Agent answer.

    Returns:
        tuple[int, str]: Score from 1 to 5 (0 when the judge failed) and its reason.
    """
    try:
        response = await model.ainvoke(
            [
                SystemMessage(content=_JUDGE_PROMPT),
                HumanMessage(
                    content=f"Request:\n{prompt}\n\nRubric:\n{rubric}\n\nAnswer:\n{answer}"
                ),
            ]
        )
        # [Providers] Some models return content blocks rather than a plain string
        text = LangChainModelProvider._extract_text_content(getattr(response, "content", ""))
        verdict = json.loads(re.search(r"\{.*\}", text, re.DOTALL).group(0))  # type: ignore[union-attr]
        return int(verdict.get("score", 0)), str(verdict.get("reason", ""))
    except Exception as exc:
        return 0, f"judge failed: {exc}"
