"""
Rubric-based grading engine for incident diagnosis.

Scoring includes:
- **Keyword rubric**: Fuzzy keyword matching on diagnosis text fields.
- **Coverage gate**: If a rubric item has ``coverage_services`` and the agent
  didn't investigate those, credit is reduced (50-100% based on coverage).
- **False-positive penalty**: Listing red herring services in ``affected_services``
  deducts -0.03 per false positive.
- **Investigation outcome bonus**: Agents that traced the causal chain and found
  key evidence get a small bonus on top of the rubric score.
"""
from __future__ import annotations

from typing import Any

from .tasks.base import Task

MAX_OUTPUT_LENGTH = 8192  # Truncation constant (from repl_env pattern)


def grade_diagnosis(
    diagnosis: dict[str, Any],
    task: Task,
    investigated_services: set[str] | None = None,
    outcome: dict[str, Any] | None = None,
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
    outcome : dict[str, Any] | None
        Investigation outcome from ``_compute_outcome()``. Used for bonus scoring.

    Returns
    -------
    float
        A score in (0.01, 0.99).
    """
    if investigated_services is None:
        investigated_services = set()
    if outcome is None:
        outcome = {}

    score = 0.0

    # --- Keyword rubric with coverage gate ---
    for item in task.grading_rubric:
        if item.check(diagnosis):
            credit = item.weight

            if item.coverage_services:
                covered = len(investigated_services & set(item.coverage_services))
                total = len(item.coverage_services)
                coverage_ratio = covered / total if total > 0 else 1.0
                credit *= (0.5 + 0.5 * coverage_ratio)

            score += credit

    # --- False-positive penalty ---
    listed_services = diagnosis.get("affected_services", [])
    if isinstance(listed_services, str):
        listed_services = [s.strip() for s in listed_services.split(",")]
    listed_text = " ".join(str(s).lower() for s in listed_services)

    for rh in task.red_herrings:
        if rh.lower() in listed_text:
            score -= 0.03

    # --- Investigation outcome bonus (decoupled from diagnosis text) ---
    if outcome.get("causal_chain_traced"):
        score += 0.02  # Bonus for tracing ≥2 affected services

    efficiency = outcome.get("investigation_efficiency", 1.0)
    if efficiency <= 0.5:
        score += 0.01  # Bonus for efficient investigation (used ≤50% of steps)

    # --- Intervention bonus ---
    interventions = outcome.get("interventions_attempted", [])
    correct = task.correct_intervention
    for intervention in interventions:
        parts = intervention.split(":")
        if len(parts) == 2:
            action, svc = parts
            if (
                (action == "restart_service" and svc == correct.get("restart"))
                or (action == "rollback_deploy" and svc == correct.get("rollback"))
            ):
                score += 0.03  # Bonus for correct intervention
                break  # Only one bonus

    # Clamp to strict (0, 1)
    return round(min(0.99, max(0.01, score)), 4)
