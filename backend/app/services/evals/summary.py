"""Aggregates of an evaluation run, and the case-by-case comparison of two runs.

A case passes when most of its attempts pass: with repetitions, one unlucky answer does not
turn a good case into a regression. A regression is a case that passed in the reference run
and fails in the compared one.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import median
from typing import Any

from sqlalchemy.orm import Session

from app.models.evals import EvalResult, EvalRun

PASS_THRESHOLD = 0.5
FINAL_STATUSES = frozenset({"completed", "failed", "cancelled"})


@dataclass
class CaseOutcome:
    """How one case did across its attempts in a run.

    Attributes:
        pass_rate (float): Share of passed attempts.
        avg_steps (float): Average steps.
        output (str): Answer of the first attempt, shown in comparisons.
    """

    pass_rate: float
    avg_steps: float
    output: str

    @property
    def passed(self) -> bool:
        """Whether most attempts passed.

        Returns:
            bool: True at or above the pass threshold.
        """
        return self.pass_rate >= PASS_THRESHOLD


def case_outcomes(results: list[EvalResult]) -> dict[str, CaseOutcome]:
    """Groups the attempts of a run by case.

    Args:
        results (list[EvalResult]): Attempts of one run.

    Returns:
        dict[str, CaseOutcome]: Outcome by case id.
    """
    grouped: dict[str, list[EvalResult]] = defaultdict(list)
    for result in results:
        grouped[result.case_id].append(result)
    outcomes: dict[str, CaseOutcome] = {}
    for case_id, attempts in grouped.items():
        attempts.sort(key=lambda r: r.attempt)
        outcomes[case_id] = CaseOutcome(
            pass_rate=sum(1 for r in attempts if r.status == "passed") / len(attempts),
            avg_steps=sum(int(r.metrics.get("steps", 0)) for r in attempts) / len(attempts),
            output=attempts[0].output,
        )
    return outcomes


def _sum_costs(values: list[Any]) -> float | None:
    """Adds costs, ignoring unpriced ones.

    Args:
        values (list[Any]): Costs, None when unpriced.

    Returns:
        float | None: Total, or None when nothing had a price.
    """
    priced = [float(value) for value in values if value is not None]
    return round(sum(priced), 6) if priced else None


def run_summary(results: list[EvalResult]) -> dict[str, Any]:
    """Computes the aggregates of a run.

    Args:
        results (list[EvalResult]): Attempts of the run.

    Returns:
        dict[str, Any]: Cases, pass rate, score, first-try rate, steps, latency, costs and
        pass rate per criterion.
    """
    if not results:
        return {"cases": 0, "attempts": 0}
    outcomes = case_outcomes(results)
    criteria: dict[str, dict[str, Any]] = {}
    for result in results:
        for score in result.scores:
            entry = criteria.setdefault(
                score["criterion_id"],
                {"name": score["name"], "kind": score["kind"], "passed": 0, "total": 0},
            )
            entry["total"] += 1
            entry["passed"] += 1 if score["passed"] else 0
    latencies = [int(r.metrics.get("latency_ms", 0)) for r in results]
    agent_cost = _sum_costs([r.metrics.get("agent_cost_usd") for r in results])
    judge_cost = _sum_costs([r.metrics.get("judge_cost_usd") for r in results])
    return {
        "cases": len(outcomes),
        "attempts": len(results),
        "passed_cases": sum(1 for outcome in outcomes.values() if outcome.passed),
        "pass_rate": sum(1 for o in outcomes.values() if o.passed) / len(outcomes),
        "score": sum(r.score for r in results) / len(results),
        "first_try_rate": sum(1 for r in results if r.first_try) / len(results),
        "errors": sum(1 for r in results if r.status == "error"),
        "avg_steps": sum(int(r.metrics.get("steps", 0)) for r in results) / len(results),
        "latency_p50_ms": int(median(latencies)),
        "agent_cost_usd": agent_cost,
        "judge_cost_usd": judge_cost,
        "cost_usd": _sum_costs([agent_cost, judge_cost]),
        "criteria": criteria,
    }


def find_baseline(db: Session, run: EvalRun, active_version_id: str | None) -> EvalRun | None:
    """Finds the run a new run is compared with by default.

    The reference is the latest finished run of the live version on the same cases and
    criteria. A run of the live version itself is compared with the previous one.

    Args:
        db (Session): Database session.
        run (EvalRun): Run to compare.
        active_version_id (str | None): Live version of the agent.

    Returns:
        EvalRun | None: Reference run, or None when the live version was never evaluated on
        this dataset content.
    """
    if active_version_id is None:
        return None
    return (
        db.query(EvalRun)
        .filter(
            EvalRun.dataset_id == run.dataset_id,
            EvalRun.dataset_hash == run.dataset_hash,
            EvalRun.agent_version_id == active_version_id,
            EvalRun.status == "completed",
            EvalRun.id != run.id,
            EvalRun.created_at <= run.created_at,
        )
        .order_by(EvalRun.created_at.desc())
        .first()
    )


def _change(base: CaseOutcome | None, target: CaseOutcome | None) -> str:
    """Names how a case moved between two runs.

    Args:
        base (CaseOutcome | None): Outcome in the reference run.
        target (CaseOutcome | None): Outcome in the compared run.

    Returns:
        str: regression, fixed, unchanged_pass, unchanged_fail, new or removed.
    """
    if base is None:
        return "new"
    if target is None:
        return "removed"
    if base.passed and not target.passed:
        return "regression"
    if not base.passed and target.passed:
        return "fixed"
    return "unchanged_pass" if target.passed else "unchanged_fail"


def failure_reasons(results: list[EvalResult]) -> dict[str, list[str]]:
    """Lists, per case, what made its attempts fail and how often.

    Args:
        results (list[EvalResult]): Attempts of one run.

    Returns:
        dict[str, list[str]]: Labels such as ``"Under 30 s (2/3)"`` by case id, most frequent
        first; errors count as ``"Error"``.
    """
    counts: dict[str, Counter[str]] = {}
    attempts: Counter[str] = Counter()
    for result in results:
        attempts[result.case_id] += 1
        tally = counts.setdefault(result.case_id, Counter())
        if result.status == "error":
            tally["Error"] += 1
            continue
        for score in result.scores or []:
            if not score.get("passed"):
                tally[str(score.get("name") or "Criterion")] += 1
    return {
        case_id: [f"{name} ({n}/{attempts[case_id]})" for name, n in tally.most_common()]
        for case_id, tally in counts.items()
    }


def compare_runs(
    base: EvalRun,
    base_results: list[EvalResult],
    target: EvalRun,
    target_results: list[EvalResult],
) -> list[dict[str, Any]]:
    """Compares two runs case by case, in the compared run's case order.

    Args:
        base (EvalRun): Reference run.
        base_results (list[EvalResult]): Its attempts.
        target (EvalRun): Compared run.
        target_results (list[EvalResult]): Its attempts.

    Returns:
        list[dict[str, Any]]: One entry per case, regressions first.
    """
    base_outcomes = case_outcomes(base_results)
    target_outcomes = case_outcomes(target_results)
    base_failures = failure_reasons(base_results)
    target_failures = failure_reasons(target_results)
    cases: dict[str, dict[str, Any]] = {}
    for case in [*target.snapshot.get("cases", []), *base.snapshot.get("cases", [])]:
        cases.setdefault(case["id"], case)
    order = {"regression": 0, "fixed": 1, "unchanged_fail": 2, "new": 3, "removed": 4}
    entries: list[dict[str, Any]] = []
    for case_id, case in cases.items():
        base_outcome = base_outcomes.get(case_id)
        target_outcome = target_outcomes.get(case_id)
        entries.append(
            {
                "case_id": case_id,
                "input": case.get("input", ""),
                "tags": case.get("tags", []),
                "base_pass_rate": base_outcome.pass_rate if base_outcome else None,
                "target_pass_rate": target_outcome.pass_rate if target_outcome else None,
                "change": _change(base_outcome, target_outcome),
                "base_output": base_outcome.output if base_outcome else None,
                "target_output": target_outcome.output if target_outcome else None,
                "base_steps": base_outcome.avg_steps if base_outcome else None,
                "target_steps": target_outcome.avg_steps if target_outcome else None,
                "base_failures": base_failures.get(case_id, []),
                "target_failures": target_failures.get(case_id, []),
            }
        )
    entries.sort(key=lambda entry: order.get(entry["change"], 5))
    return entries
