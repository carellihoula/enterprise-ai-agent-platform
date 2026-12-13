"""Pydantic schemas of the evaluation API: datasets, cases, criteria, runs and results."""

import re
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

OutputCriterion = Literal[
    "contains", "not_contains", "regex", "json_valid", "min_urls", "max_length"
]
TrajectoryCriterion = Literal["max_steps", "no_failed_tools", "max_cost_usd", "max_latency_seconds"]
JudgeCriterion = Literal["judge_rubric", "judge_reference", "judge_groundedness"]
CriterionType = OutputCriterion | TrajectoryCriterion | JudgeCriterion

OUTPUT_TYPES = frozenset(OutputCriterion.__args__)  # type: ignore[attr-defined]
TRAJECTORY_TYPES = frozenset(TrajectoryCriterion.__args__)  # type: ignore[attr-defined]
JUDGE_TYPES = frozenset(JudgeCriterion.__args__)  # type: ignore[attr-defined]

# [Value Kinds] Which criteria read a number, a text, or nothing from ``value``
_NUMERIC = frozenset({"min_urls", "max_length", "max_steps", "max_cost_usd", "max_latency_seconds"})
_TEXTUAL = frozenset({"contains", "not_contains", "regex", "judge_rubric"})


class EvalCriterion(BaseModel):
    """A criterion every answer of a dataset is scored on.

    Attributes:
        id (str): Stable identifier, used to compare a criterion across runs.
        type (CriterionType): What is checked.
        name (str): Label shown in results.
        value (str | float | None): Text (contains, regex, judge instruction) or number
            (counts, limits) the criterion needs; None for criteria without one.
    """

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), max_length=36)
    type: CriterionType
    name: str = Field(..., min_length=1, max_length=120)
    value: str | float | None = None

    @model_validator(mode="after")
    def _check_value(self) -> "EvalCriterion":
        """Checks that the value fits the criterion type.

        Returns:
            EvalCriterion: The validated criterion.

        Raises:
            ValueError: If a number or text is missing or invalid.
        """
        if self.type in _NUMERIC:
            if not isinstance(self.value, int | float) or isinstance(self.value, bool):
                raise ValueError(f"'{self.name}' needs a number.")
            if self.value <= 0:
                raise ValueError(f"'{self.name}' needs a number above 0.")
        elif self.type in _TEXTUAL:
            if not isinstance(self.value, str) or not self.value.strip():
                raise ValueError(f"'{self.name}' needs a text.")
            if len(self.value) > 4000:
                raise ValueError(f"'{self.name}' is longer than 4000 characters.")
            if self.type == "regex":
                try:
                    re.compile(self.value)
                except re.error as exc:
                    raise ValueError(
                        f"'{self.name}' is not a valid regular expression: {exc}"
                    ) from exc
        else:
            self.value = None
        return self


def _clean_list(values: list[str]) -> list[str]:
    """Strips entries and drops empty or duplicate ones.

    Args:
        values (list[str]): Raw entries.

    Returns:
        list[str]: Cleaned entries, in order.
    """
    seen: list[str] = []
    for value in values:
        text = value.strip()
        if text and text not in seen:
            seen.append(text)
    return seen


class EvalCaseChecks(BaseModel):
    """What one case expects from the answer and from the path the agent takes.

    Attributes:
        must_contain (list[str]): Texts the answer must include.
        must_not_contain (list[str]): Texts the answer must not include.
        expected_tools (list[str]): Tools the agent must call (short or full name).
        forbidden_tools (list[str]): Tools the agent must never call.
        expected_subagents (list[str]): Sub-agents the agent must delegate to.
        max_steps (int | None): Most tool calls and delegations allowed for this case.
    """

    must_contain: list[str] = Field(default_factory=list, max_length=20)
    must_not_contain: list[str] = Field(default_factory=list, max_length=20)
    expected_tools: list[str] = Field(default_factory=list, max_length=20)
    forbidden_tools: list[str] = Field(default_factory=list, max_length=20)
    expected_subagents: list[str] = Field(default_factory=list, max_length=20)
    max_steps: int | None = Field(default=None, ge=1, le=100)

    @field_validator(
        "must_contain",
        "must_not_contain",
        "expected_tools",
        "forbidden_tools",
        "expected_subagents",
    )
    @classmethod
    def _clean(cls, values: list[str]) -> list[str]:
        """Strips and deduplicates list entries.

        Args:
            values (list[str]): Raw entries.

        Returns:
            list[str]: Cleaned entries.
        """
        return _clean_list(values)


class EvalJudgeConfig(BaseModel):
    """Model judging the answers, among the workspace models.

    Attributes:
        provider_id (str): Provider adapter identifier.
        provider_config_id (str | None): Workspace provider configuration whose key is used.
        model_name (str): Model identifier.
    """

    provider_id: str = Field(..., min_length=1, max_length=100)
    provider_config_id: str | None = Field(default=None, max_length=36)
    model_name: str = Field(..., min_length=1, max_length=200)


class EvalCaseInput(BaseModel):
    """A case to create or replace.

    Attributes:
        input (str): Question sent to the agent.
        expected_output (str | None): Reference answer.
        checks (EvalCaseChecks): Case expectations.
        tags (list[str]): Labels.
        source (str | None): Origin of the case.
    """

    input: str = Field(..., min_length=1, max_length=20000)
    expected_output: str | None = Field(default=None, max_length=20000)
    checks: EvalCaseChecks = Field(default_factory=EvalCaseChecks)
    tags: list[str] = Field(default_factory=list, max_length=20)
    source: Literal["manual", "import", "playground", "trace"] | None = "manual"

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, values: list[str]) -> list[str]:
        """Strips, lowercases and deduplicates tags.

        Args:
            values (list[str]): Raw tags.

        Returns:
            list[str]: Cleaned tags of at most 40 characters.
        """
        return _clean_list([value.lower()[:40] for value in values])

    @field_validator("expected_output")
    @classmethod
    def _blank_to_none(cls, value: str | None) -> str | None:
        """Treats a blank reference as no reference.

        Args:
            value (str | None): Raw reference.

        Returns:
            str | None: The reference, or None when blank.
        """
        return value if value and value.strip() else None


class EvalCaseResponse(EvalCaseInput):
    """A stored case.

    Attributes:
        id (str): Case UUID.
        position (int): Display order.
        created_at (datetime): Creation timestamp.
    """

    id: str
    position: int
    created_at: datetime


class EvalCaseImportRequest(BaseModel):
    """Cases to append to a dataset in one call.

    Attributes:
        cases (list[EvalCaseInput]): Cases, in order.
    """

    cases: list[EvalCaseInput] = Field(..., min_length=1, max_length=500)


class EvalDatasetInput(BaseModel):
    """Settings of a dataset to create or update.

    Attributes:
        name (str): Dataset name.
        description (str | None): What it covers.
        criteria (list[EvalCriterion]): Criteria applied to every case.
        judge (EvalJudgeConfig | None): Judge model.
        repetitions (int): Default runs of each case.
        allow_side_effect_tools (bool): Lets tools that change data run.
    """

    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    criteria: list[EvalCriterion] = Field(default_factory=list, max_length=30)
    judge: EvalJudgeConfig | None = None
    repetitions: int = Field(default=1, ge=1, le=5)
    allow_side_effect_tools: bool = False


class EvalDatasetCreate(EvalDatasetInput):
    """A dataset to create for an agent.

    Attributes:
        agent_id (str): Evaluated agent.
    """

    agent_id: str = Field(..., max_length=36)


class EvalRunBrief(BaseModel):
    """Short view of a run, for lists and the latest-run badge.

    Attributes:
        id (str): Run UUID.
        dataset_id (str): Dataset evaluated.
        agent_id (str): Agent evaluated.
        target_label (str): "Draft" or "vN".
        agent_version_id (str | None): Version evaluated.
        status (str): Run status.
        total (int): Attempts planned.
        done (int): Attempts finished.
        summary (dict[str, Any]): Aggregates.
        created_by_name (str | None): Launching user.
        created_at (datetime): Launch time.
        finished_at (datetime | None): End time.
    """

    id: str
    dataset_id: str
    agent_id: str
    target_label: str
    agent_version_id: str | None
    status: str
    total: int
    done: int
    summary: dict[str, Any]
    created_by_name: str | None = None
    created_at: datetime
    finished_at: datetime | None


class EvalDatasetResponse(BaseModel):
    """A dataset with its settings and counts.

    Attributes:
        id (str): Dataset UUID.
        agent_id (str): Evaluated agent.
        agent_name (str): Its name.
        name (str): Dataset name.
        description (str | None): What it covers.
        criteria (list[EvalCriterion]): Criteria.
        judge (EvalJudgeConfig | None): Judge model.
        repetitions (int): Default runs of each case.
        allow_side_effect_tools (bool): Whether tools that change data run.
        revision (int): Current revision.
        case_count (int): Number of cases.
        last_run (EvalRunBrief | None): Latest run.
        can_edit (bool): Whether the caller may change the dataset and launch runs.
        updated_at (datetime): Last change.
    """

    id: str
    agent_id: str
    agent_name: str
    name: str
    description: str | None
    criteria: list[EvalCriterion]
    judge: EvalJudgeConfig | None
    repetitions: int
    allow_side_effect_tools: bool
    revision: int
    case_count: int
    last_run: EvalRunBrief | None = None
    can_edit: bool = False
    updated_at: datetime


class EvalDatasetDetail(EvalDatasetResponse):
    """A dataset with its cases.

    Attributes:
        cases (list[EvalCaseResponse]): Cases, in order.
        cost_per_attempt_usd (float | None): Average cost of one attempt in the latest run,
            to estimate the next one.
    """

    cases: list[EvalCaseResponse]
    cost_per_attempt_usd: float | None = None


class EvalRunCreate(BaseModel):
    """A run to launch.

    Attributes:
        target (str): "draft", or the UUID or number of a published version.
        repetitions (int | None): Runs of each case; the dataset default when omitted.
        cost_limit_usd (float | None): Stop once the run cost reaches this amount.
        concurrency (int): Attempts run at the same time; lower it for providers with a
            requests-per-minute quota.
    """

    target: str = Field(default="draft", max_length=36)
    repetitions: int | None = Field(default=None, ge=1, le=5)
    cost_limit_usd: float | None = Field(default=None, gt=0, le=1000)
    concurrency: int = Field(default=3, ge=1, le=5)


class EvalResultResponse(BaseModel):
    """One attempt of a case.

    Attributes:
        id (str): Result UUID.
        case_id (str): Case evaluated.
        attempt (int): Attempt number.
        status (str): passed, failed or error.
        output (str): Answer.
        trajectory (list[dict[str, Any]]): Steps of the agent.
        metrics (dict[str, Any]): Path and cost metrics.
        scores (list[dict[str, Any]]): Criterion scores with reasons.
        score (float): Share of criteria passed.
        first_try (bool): Solved without failed tools or limits.
        error (str | None): Why the agent could not answer.
    """

    id: str
    case_id: str
    attempt: int
    status: str
    output: str
    trajectory: list[dict[str, Any]]
    metrics: dict[str, Any]
    scores: list[dict[str, Any]]
    score: float
    first_try: bool
    error: str | None


class EvalRunDetail(EvalRunBrief):
    """A run with its frozen cases, its results and how it compares with the baseline.

    Attributes:
        dataset_name (str): Dataset name.
        agent_name (str): Agent name.
        repetitions (int): Runs of each case.
        allow_side_effect_tools (bool): Whether tools that change data could run.
        cost_limit_usd (float | None): Spending cap.
        concurrency (int): Attempts run at the same time.
        judge (dict[str, Any] | None): Judge model.
        error (str | None): Why the run failed.
        cases (list[dict[str, Any]]): Frozen cases.
        criteria (list[dict[str, Any]]): Frozen criteria.
        results (list[EvalResultResponse]): Attempts.
        baseline_run_id (str | None): Run it is compared with by default.
        can_edit (bool): Whether the caller may cancel or relaunch it.
    """

    dataset_name: str
    agent_name: str
    repetitions: int
    allow_side_effect_tools: bool
    cost_limit_usd: float | None
    concurrency: int
    judge: dict[str, Any] | None
    error: str | None
    cases: list[dict[str, Any]]
    criteria: list[dict[str, Any]]
    results: list[EvalResultResponse]
    baseline_run_id: str | None = None
    can_edit: bool = False


class EvalCaseComparison(BaseModel):
    """How one case did in two runs.

    Attributes:
        case_id (str): Case.
        input (str): Question.
        tags (list[str]): Labels.
        base_pass_rate (float | None): Share of passed attempts in the base run; None when
            the case is missing there.
        target_pass_rate (float | None): Same in the compared run.
        change (str): regression, fixed, unchanged_pass, unchanged_fail, new or removed.
        base_output (str | None): An answer of the base run.
        target_output (str | None): An answer of the compared run.
        base_steps (float | None): Average steps in the base run.
        target_steps (float | None): Average steps in the compared run.
        base_failures (list[str]): Failed criteria in the base run, with their frequency.
        target_failures (list[str]): Same in the compared run.
    """

    case_id: str
    input: str
    tags: list[str]
    base_pass_rate: float | None
    target_pass_rate: float | None
    change: str
    base_output: str | None
    target_output: str | None
    base_steps: float | None
    target_steps: float | None
    base_failures: list[str] = Field(default_factory=list)
    target_failures: list[str] = Field(default_factory=list)


class EvalComparisonResponse(BaseModel):
    """Two runs of the same dataset compared case by case.

    Attributes:
        base (EvalRunBrief): Reference run.
        target (EvalRunBrief): Compared run.
        same_dataset (bool): Whether both evaluated the same cases and criteria.
        regressions (int): Cases passing in the base run and failing in the compared one.
        fixed (int): Cases failing in the base run and passing in the compared one.
        cases (list[EvalCaseComparison]): Per-case comparison.
    """

    base: EvalRunBrief
    target: EvalRunBrief
    same_dataset: bool
    regressions: int
    fixed: int
    cases: list[EvalCaseComparison]


class EvalAgentSummary(BaseModel):
    """Latest evaluation results of an agent, for the publish dialog and the agent editor.

    Attributes:
        draft (EvalRunBrief | None): Latest run of the current draft (same configuration).
        live (EvalRunBrief | None): Latest run of the live version on the same dataset.
        regressions (int | None): Regressions of the draft run against the live one.
        history (list[EvalRunBrief]): Completed runs of the agent, newest first.
    """

    draft: EvalRunBrief | None = None
    live: EvalRunBrief | None = None
    regressions: int | None = None
    history: list[EvalRunBrief] = Field(default_factory=list)
