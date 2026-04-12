"""
Base Task dataclass and RubricItem definition shared by all task files.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RubricItem:
    """
    A single grading criterion.

    field      – which diagnosis key to check: "root_cause", "affected_services",
                 "severity", or "remediation"
    keywords   – at least ONE must appear (case-insensitive substring match) for
                 this item to award credit
    weight     – score contribution (all items in a task sum to 1.0)
    """

    field: str
    keywords: list[str]
    weight: float
    coverage_services: list[str] = field(default_factory=list)

    def check(self, diagnosis: dict[str, Any]) -> bool:
        value = diagnosis.get(self.field, "")
        if isinstance(value, list):
            # e.g. affected_services is a list – join to a single string for matching
            text = " ".join(str(v) for v in value).lower()
        else:
            text = str(value).lower()
        return any(kw.lower() in text for kw in self.keywords)


@dataclass
class Task:
    """All static data that defines one incident scenario."""

    task_id: str
    difficulty: str  # "easy" | "medium" | "hard"
    description: str
    max_steps: int

    # Service topology
    services: list[dict[str, Any]] = field(default_factory=list)
    dependencies: dict[str, list[str]] = field(default_factory=dict)

    # Alert feed shown at reset
    alerts: list[dict[str, Any]] = field(default_factory=list)

    # Pre-generated investigation data
    logs: dict[str, list[str]] = field(default_factory=dict)
    metrics: dict[str, dict[str, Any]] = field(default_factory=dict)
    configs: dict[str, dict[str, Any]] = field(default_factory=dict)
    traces: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    # Grading
    root_cause: dict[str, Any] = field(default_factory=dict)
    grading_rubric: list[RubricItem] = field(default_factory=list)

    # Investigation metadata (used for reward shaping)
    affected_services: list[str] = field(default_factory=list)
    red_herrings: list[str] = field(default_factory=list)
    symptom_keywords: list[str] = field(default_factory=list)
    key_evidence_keywords: list[str] = field(default_factory=list)

    # Partial observability: services requiring access request before investigation
    locked_services: list[str] = field(default_factory=list)

    # Correct intervention: which service to restart/rollback for bonus points
    correct_intervention: dict[str, str] = field(default_factory=dict)
    # e.g. {"restart": "user-service"} or {"rollback": "node-2"}
