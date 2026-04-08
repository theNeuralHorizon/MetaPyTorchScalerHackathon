"""
Rubric-based grading engine for incident diagnosis.

Each task carries a ``grading_rubric`` – a list of :class:`RubricItem` objects.
When the agent submits a ``diagnose()`` command the grader walks the rubric and
accumulates credit for every item whose fuzzy-keyword check passes.

Keyword matching is intentionally forgiving: normalised to lowercase, substring
check, so "database port misconfigured" and "wrong port in db config" both hit.
"""
from __future__ import annotations

from typing import Any

from .tasks.base import Task


def grade_diagnosis(diagnosis: dict[str, Any], task: Task) -> float:
    """
    Score a diagnosis dict against the task's rubric.

    Parameters
    ----------
    diagnosis : dict
        Keys expected: ``root_cause``, ``affected_services``, ``severity``,
        ``remediation``.  Values can be ``str`` or ``list[str]``.
    task : Task
        Loaded task with ``grading_rubric`` populated.

    Returns
    -------
    float
        A score in [0.0, 1.0].
    """
    score = 0.0
    for item in task.grading_rubric:
        if item.check(diagnosis):
            score += item.weight
    # Clamp to strict (0, 1) — validator rejects exactly 0.0 and 1.0
    score = round(min(0.99, max(0.01, score)), 4)
    return score
