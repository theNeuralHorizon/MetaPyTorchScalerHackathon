"""
Base Task dataclass and RubricItem definition shared by all task files.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RubricItem:
    """
    A single grading criterion based purely on investigation outcomes.

    metric     – which outcome list to check: "services_investigated",
                 "evidence_found", or "red_herrings_visited"
    keywords   – at least ONE must appear for this item to match
    weight     – score contribution (all items in a task sum to 1.0)
    must_avoid – if True, awards credit ONLY if none of the keywords are found
    """

    metric: str
    keywords: list[str]
    weight: float
    must_avoid: bool = False

    def check(self, outcome: dict[str, Any]) -> bool:
        values = outcome.get(self.metric, [])
        text = " ".join(str(v) for v in values).lower()
        found = any(kw.lower() in text for kw in self.keywords)
        return not found if self.must_avoid else found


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
