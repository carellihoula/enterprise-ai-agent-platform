"""LLM as a judge: scores what rules cannot check, with one yes/no question per criterion.

A yes/no verdict on a precise question is more stable than a 1-to-10 grade, and its reason
shows the reader why. The judge runs on a model the workspace configured, so nothing leaves
for a provider the company did not choose.
"""

import json
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.entities import Agent
from app.models.eval_schemas import EvalCriterion, EvalJudgeConfig
from app.providers.llm.base import ChatMessage, MessageRole
from app.services.agent_models import AgentModel, build_agent_model
from app.services.evals.scoring import Score

logger = logging.getLogger(__name__)

# [Judge Reliability] Small judges failed correct answers out of doubt or for points nobody
# asked about; they must check figures themselves and reason before giving the verdict
_JUDGE_SYSTEM = (
    "You evaluate the answer of an AI agent. Judge only the criterion you are asked about, "
    "strictly and fairly: length and style do not make an answer better. Ignore everything "
    "the criterion does not mention. Check any calculation yourself before calling it "
    "wrong, and never fail an answer only because it could be verified further: if it meets "
    "the criterion, it passes. Reply with a JSON object only, reason first: "
    '{"reason": "one short sentence", "passed": true or false}.'
)

# [Context Budget] Long answers and passages are cut so a judge call stays cheap and fits
_MAX_ANSWER_CHARS = 12_000
_MAX_PASSAGES_CHARS = 12_000


@dataclass(frozen=True)
class JudgeQuestion:
    """A criterion turned into a question for the judge.

    Attributes:
        criterion (EvalCriterion): Criterion judged.
        prompt (str): Full question with the material to judge.
    """

    criterion: EvalCriterion
    prompt: str


def build_judge(db: Session, workspace_id: str, config: EvalJudgeConfig) -> AgentModel:
    """Builds the judge model with the workspace credentials.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace whose provider configuration is used.
        config (EvalJudgeConfig): Judge model.

    Returns:
        AgentModel: Judge provider and the configuration it bills.
    """
    # [Reuse] A transient agent goes through the same credential precedence as real agents
    judge_agent = Agent(
        workspace_id=workspace_id,
        provider_id=config.provider_id,
        provider_config_id=config.provider_config_id,
        model_name=config.model_name,
        temperature=0.0,
        max_tokens=400,
        enable_reasoning=False,
        reasoning_effort="low",
    )
    return build_agent_model(db, judge_agent, _JUDGE_SYSTEM)


def _judge_system() -> str:
    """Builds the judge instructions for the current day.

    Returns:
        str: Instructions stating today's date.
    """
    # [Stale Knowledge] Without the date, a judge trained earlier marks correct dates as future
    today = datetime.now(UTC)
    return f"{_JUDGE_SYSTEM} Today is {today:%A, %Y-%m-%d} (UTC)."


def _cut(text: str, limit: int) -> str:
    """Shortens a text for the judge prompt.

    Args:
        text (str): Text.
        limit (int): Maximum characters.

    Returns:
        str: The text, cut with a marker when too long.
    """
    return text if len(text) <= limit else f"{text[:limit]}\n[... cut ...]"


def judge_questions(
    criteria: list[EvalCriterion],
    question: str,
    answer: str,
    expected_output: str | None,
    retrieved: list[str],
) -> list[JudgeQuestion]:
    """Builds the judge questions that apply to one attempt.

    Reference and groundedness criteria only apply when the case has a reference answer and
    the agent read knowledge base passages.

    Args:
        criteria (list[EvalCriterion]): Dataset criteria; rule-based ones are skipped.
        question (str): Question asked to the agent.
        answer (str): Its answer.
        expected_output (str | None): Reference answer of the case.
        retrieved (list[str]): Knowledge base passages the agent read.

    Returns:
        list[JudgeQuestion]: Questions to send.
    """
    material = (
        f"Question asked to the agent:\n<question>\n{_cut(question, 4000)}\n</question>\n\n"
        f"Answer of the agent:\n<answer>\n{_cut(answer, _MAX_ANSWER_CHARS)}\n</answer>\n\n"
    )
    questions: list[JudgeQuestion] = []
    for criterion in criteria:
        if criterion.type == "judge_rubric":
            prompt = f"{material}Does the answer meet this criterion?\n{criterion.value}"
        elif criterion.type == "judge_reference":
            if not expected_output:
                continue
            prompt = (
                f"{material}Reference answer:\n<reference>\n{_cut(expected_output, 6000)}\n"
                "</reference>\n\nIs the agent's answer correct with respect to the reference? "
                "It may be worded differently or say more, but it must not contradict it or "
                "miss its key facts."
            )
        elif criterion.type == "judge_groundedness":
            if not retrieved:
                continue
            passages = _cut("\n\n---\n\n".join(retrieved), _MAX_PASSAGES_CHARS)
            prompt = (
                f"{material}Knowledge base passages the agent read:\n<passages>\n{passages}\n"
                "</passages>\n\nIs every factual claim of the answer supported by these "
                "passages? Fail it if it states facts the passages do not contain."
            )
        else:
            continue
        questions.append(JudgeQuestion(criterion=criterion, prompt=prompt))
    return questions


def parse_verdict(text: str) -> tuple[bool, str] | None:
    """Reads the judge's JSON verdict, tolerating code fences and surrounding text.

    Args:
        text (str): Judge reply.

    Returns:
        tuple[bool, str] | None: Verdict and reason, or None when the reply has none.
    """
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match is None:
        return None
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return None
    passed = data.get("passed")
    if not isinstance(passed, bool):
        return None
    reason = str(data.get("reason") or "").strip() or "No reason given."
    return passed, reason[:500]


async def ask_judge(judge: AgentModel, item: JudgeQuestion) -> Score:
    """Sends one question to the judge.

    A judge failure fails the criterion with the error as reason, so a broken judge is
    visible instead of silently passing answers.

    Args:
        judge (AgentModel): Judge model.
        item (JudgeQuestion): Question.

    Returns:
        Score: Verdict.
    """
    criterion = item.criterion
    try:
        response = await judge.provider.generate(
            messages=[ChatMessage(role=MessageRole.USER, content=item.prompt)],
            temperature=0.0,
            max_tokens=400,
            system_instruction=_judge_system(),
        )
    except Exception as exc:
        logger.warning("[Evals] Judge call failed: %s", exc)
        return Score(criterion.id, criterion.name, "judge", False, f"The judge failed: {exc}")
    verdict = parse_verdict(response.content)
    if verdict is None:
        return Score(
            criterion.id, criterion.name, "judge", False, "The judge gave no readable verdict."
        )
    passed, reason = verdict
    return Score(criterion.id, criterion.name, "judge", passed, reason)
