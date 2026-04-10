"""
Rubric-based grading engine for incident diagnosis.

Each task carries a ``grading_rubric`` – a list of :class:`RubricItem` objects.
When the agent submits a ``diagnose()`` command the grader walks the rubric and
accumulates credit for every item whose fuzzy-keyword check passes.

Scoring includes:
- **Coverage gate**: If a rubric item has ``coverage_services`` set and the agent
  didn't investigate those services, credit is reduced (50-100% based on coverage).
- **False-positive penalty**: Listing red herring services in ``affected_services``
  deducts -0.03 per false positive.
"""
from __future__ import annotations

from typing import Any

from .tasks.base import Task


def grade_diagnosis(
    diagnosis: dict[str, Any],
    task: Task,
    investigated_services: set[str] | None = None,
) -> float:
    """
    Score a diagnosis dict against the task's rubric.

    Parameters
    ----------
    diagnosis : dict
        Keys: ``root_cause``, ``affected_services``, ``severity``, ``remediation``.
    task : Task
        Loaded task with ``grading_rubric`` populated.
    investigated_services : set[str] | None
        Services the agent actually investigated. Used for coverage gating.

    Returns
    -------
    float
        A score in (0.01, 0.99).
    """
    if investigated_services is None:
        investigated_services = set()

    score = 0.0

    for item in task.grading_rubric:
        if item.check(diagnosis):
            credit = item.weight

            # Coverage gate: if this item requires investigation of specific
            # services, reduce credit proportionally to how many were covered.
            if item.coverage_services:
                covered = len(investigated_services & set(item.coverage_services))
                total = len(item.coverage_services)
                coverage_ratio = covered / total if total > 0 else 1.0
                # 50% base credit + 50% from coverage (so 0 coverage = 50%, full = 100%)
                credit *= (0.5 + 0.5 * coverage_ratio)

            score += credit

    # False-positive penalty: deduct for listing red herrings as affected
    listed_services = diagnosis.get("affected_services", [])
    if isinstance(listed_services, str):
        listed_services = [s.strip() for s in listed_services.split(",")]
    listed_text = " ".join(str(s).lower() for s in listed_services)

    for rh in task.red_herrings:
        if rh.lower() in listed_text:
            score -= 0.03

    # Clamp to strict (0, 1) — validator rejects exactly 0.0 and 1.0
    return round(min(0.99, max(0.01, score)), 4)
