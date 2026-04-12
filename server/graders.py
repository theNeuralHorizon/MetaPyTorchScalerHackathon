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
    outcome: dict[str, Any],
    task: Task,
) -> float:
    """
    Score the investigation outcome against the task's rubric.

    Parameters
    ----------
    outcome : dict
        Keys: ``services_investigated``, ``evidence_found``, ``red_herrings_visited``.
    task : Task
        Loaded task with ``grading_rubric`` populated.

    Returns
    -------
    float
        A score in (0.01, 0.99).
    """

    score = 0.0

    for item in task.grading_rubric:
        if item.check(outcome):
            score += item.weight

    # False-positive penalty: deduct for visiting red herrings
    red_herrings_visited = outcome.get("red_herrings_visited", [])
    for rh in task.red_herrings:
        # Check if the red herring was investigated
        if any(rh.lower() in str(srv).lower() for srv in red_herrings_visited):
            score -= 0.03

    # Clamp to strict (0, 1) — validator rejects exactly 0.0 and 1.0
    return round(min(0.99, max(0.01, score)), 4)

