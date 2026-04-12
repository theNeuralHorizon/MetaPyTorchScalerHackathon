"""
Pydantic models for IncidentEnv: Action, Observation, and State.
"""
from __future__ import annotations

from typing import Any

from openenv.core import Action, Observation, State


class IncidentAction(Action):
    """A text command issued by the agent to investigate the incident."""

    command: str = ""


class IncidentObservation(Observation):
    """
    Everything the agent sees after each step, including the result of its
    last command and the overall investigation context.
    """

    task_id: str = ""
    task_description: str = ""

    # Output from the last issued command
    result: str = ""
    result_type: str = "info"  # logs | metrics | config | trace | alerts | services | error | info

    # Live alert feed
    active_alerts: list[dict[str, Any]] = []

    # Navigation helpers
    available_commands: list[str] = []
    step_number: int = 0
    max_steps: int = 20
    last_command_status: str = "success"

    # Investigation bookkeeping
    services_investigated: list[str] = []
    investigation_progress: float = 0.0  # 0.0–1.0


class IncidentState(State):
    """
    Server-side state snapshot (returned by /state endpoint).
    Includes investigation outcome metrics for RL training analysis.
    """

    task_id: str = ""
    current_score: float = 0.0
    root_cause_found: bool = False

    # Investigation outcome metrics (updated per step)
    services_investigated_count: int = 0
    evidence_found_count: int = 0
    red_herrings_visited_count: int = 0
