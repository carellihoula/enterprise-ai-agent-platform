"""Golden dataset helpers: frozen snapshots, revisions and launching runs.

A run freezes the cases and criteria it evaluates. Their hash tells whether two runs
evaluated the same thing, so a score is never compared with one obtained on other questions.
"""

from decimal import Decimal
from typing import Any

from fastapi import status
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models.entities import Agent
from app.models.eval_schemas import JUDGE_TYPES, EvalCaseInput, EvalCriterion
from app.models.evals import EvalCase, EvalDataset, EvalRun
from app.services.agent_versions import find_version, load_draft_config, stable_hash
from app.services.evals.runner import start_run

DRAFT_TARGET = "draft"
# [Cost Guard] Upper bound on attempts in one run, whatever the dataset size and repetitions
MAX_ATTEMPTS = 500


def case_dict(case: EvalCase) -> dict[str, Any]:
    """Serializes a case for snapshots and responses.

    Args:
        case (EvalCase): Stored case.

    Returns:
        dict[str, Any]: Case fields.
    """
    return {
        "id": case.id,
        "position": case.position,
        "input": case.input,
        "expected_output": case.expected_output,
        "checks": case.checks or {},
        "tags": case.tags or [],
        "source": case.source,
        "created_at": case.created_at,
    }


def ordered_cases(db: Session, dataset_id: str) -> list[EvalCase]:
    """Loads the cases of a dataset in display order.

    Args:
        db (Session): Database session.
        dataset_id (str): Dataset UUID.

    Returns:
        list[EvalCase]: Cases.
    """
    return (
        db.query(EvalCase)
        .filter(EvalCase.dataset_id == dataset_id)
        .order_by(EvalCase.position, EvalCase.created_at)
        .all()
    )


def dataset_snapshot(dataset: EvalDataset, cases: list[EvalCase]) -> dict[str, Any]:
    """Freezes what a run evaluates.

    Args:
        dataset (EvalDataset): Dataset.
        cases (list[EvalCase]): Its cases.

    Returns:
        dict[str, Any]: ``cases`` (without timestamps) and ``criteria``.
    """
    frozen = []
    for case in cases:
        entry = case_dict(case)
        entry.pop("created_at")
        frozen.append(entry)
    return {"cases": frozen, "criteria": dataset.criteria or []}


def snapshot_hash(snapshot: dict[str, Any]) -> str:
    """Hashes the evaluated content, ignoring display order and case origin.

    Args:
        snapshot (dict[str, Any]): Frozen cases and criteria.

    Returns:
        str: SHA-256 hex digest.
    """
    cases = sorted(
        (
            {
                "id": case["id"],
                "input": case["input"],
                "expected_output": case.get("expected_output"),
                "checks": case.get("checks") or {},
            }
            for case in snapshot.get("cases", [])
        ),
        key=lambda case: case["id"],
    )
    return stable_hash({"cases": cases, "criteria": snapshot.get("criteria", [])})


def apply_case(case: EvalCase, payload: EvalCaseInput) -> None:
    """Copies validated case fields onto a stored case.

    Args:
        case (EvalCase): Case to fill.
        payload (EvalCaseInput): Validated fields.
    """
    case.input = payload.input
    case.expected_output = payload.expected_output
    case.checks = payload.checks.model_dump()
    case.tags = payload.tags
    if payload.source:
        case.source = payload.source


def bump_revision(dataset: EvalDataset) -> None:
    """Marks a change to the cases or criteria of a dataset.

    Args:
        dataset (EvalDataset): Dataset changed.
    """
    dataset.revision = (dataset.revision or 0) + 1


def _resolve_target(db: Session, agent: Agent, target: str) -> tuple[str | None, int | None]:
    """Resolves the target of a run.

    Args:
        db (Session): Database session.
        agent (Agent): Evaluated agent.
        target (str): ``draft``, or a version UUID, number or ``vN``.

    Returns:
        tuple[str | None, int | None]: Version id and number; both None for the draft.
    """
    if target == DRAFT_TARGET:
        return None, None
    version = find_version(db, agent, target)
    return version.id, version.number


def launch_run(
    db: Session,
    dataset: EvalDataset,
    agent: Agent,
    target: str,
    repetitions: int | None,
    cost_limit_usd: float | None,
    user_id: str,
    concurrency: int = 3,
) -> EvalRun:
    """Creates a run from the current dataset content and starts it in the background.

    Args:
        db (Session): Database session.
        dataset (EvalDataset): Dataset to evaluate.
        agent (Agent): Its agent.
        target (str): ``draft`` or a version reference.
        repetitions (int | None): Runs of each case; the dataset default when None.
        cost_limit_usd (float | None): Spending cap.
        user_id (str): Launching user.
        concurrency (int, optional): Attempts run at the same time. Defaults to 3.

    Returns:
        EvalRun: The queued run.

    Raises:
        DomainError: 409 when the dataset has no case, needs a judge it does not have, or
            is too large; 404 when the version does not exist.
    """
    cases = ordered_cases(db, dataset.id)
    if not cases:
        raise DomainError(
            message="Add at least one case before running an evaluation.",
            error_code="EVAL_NO_CASES",
            status_code=status.HTTP_409_CONFLICT,
        )
    criteria = [EvalCriterion.model_validate(item) for item in dataset.criteria or []]
    if any(c.type in JUDGE_TYPES for c in criteria) and not dataset.judge:
        raise DomainError(
            message="Choose a judge model: this dataset has criteria scored by an LLM judge.",
            error_code="EVAL_NO_JUDGE",
            status_code=status.HTTP_409_CONFLICT,
        )
    reps = repetitions or dataset.repetitions or 1
    if len(cases) * reps > MAX_ATTEMPTS:
        raise DomainError(
            message=f"A run is limited to {MAX_ATTEMPTS} attempts (cases times repetitions).",
            error_code="EVAL_TOO_LARGE",
            status_code=status.HTTP_409_CONFLICT,
        )
    version_id, version_number = _resolve_target(db, agent, target)
    snapshot = dataset_snapshot(dataset, cases)
    run = EvalRun(
        workspace_id=dataset.workspace_id,
        dataset_id=dataset.id,
        agent_id=agent.id,
        agent_version_id=version_id,
        version_number=version_number,
        draft_hash=stable_hash(load_draft_config(db, agent)) if version_id is None else None,
        dataset_revision=dataset.revision,
        dataset_hash=snapshot_hash(snapshot),
        snapshot=snapshot,
        judge=dataset.judge,
        repetitions=reps,
        allow_side_effect_tools=dataset.allow_side_effect_tools,
        cost_limit_usd=Decimal(str(cost_limit_usd)) if cost_limit_usd else None,
        concurrency=concurrency,
        status="queued",
        total=len(cases) * reps,
        created_by=user_id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    try:
        start_run(run.id)
    except Exception:
        # [Consistency] A run that never started must not stay queued forever
        run.status = "failed"
        run.error = "The evaluation could not be started."
        db.commit()
        raise
    return run
